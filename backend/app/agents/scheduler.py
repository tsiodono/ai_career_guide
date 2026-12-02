"""Create and validate a calendar proposal without performing calendar writes."""

import json
from datetime import date, timedelta, timezone
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from openai.types.responses import ResponseUsage

from app.schemas import ScheduleProposal, SchedulerInput


class ScheduleValidationError(ValueError):
    """A safe description of a rejected schedule proposal."""


def create_schedule_proposal(
    client,
    model,
    roadmap: dict,
    request: SchedulerInput,
    proposal_version: int,
    on_usage: Callable[[str, ResponseUsage], None] | None = None,
) -> ScheduleProposal:
    prompt = (Path(__file__).resolve().parents[1] / "prompts" / "scheduler.md").read_text(encoding="utf-8")
    response = client.responses.parse(
        model=model,
        instructions=prompt,
        input=json.dumps(
            {
                "roadmap": roadmap,
                "scheduling_preferences": request.model_dump(mode="json"),
                "backend_proposal_version": proposal_version,
            },
            ensure_ascii=False,
        ),
        text_format=ScheduleProposal,
        store=False,
    )
    if response.usage is not None and on_usage is not None:
        on_usage(response.model or model, response.usage)
    result = response.output_parsed
    if result is None or result.roadmap_version != request.roadmap_version:
        raise ScheduleValidationError("Missing schedule output or incorrect roadmap version.")
    if result.proposal_version != proposal_version:
        raise ScheduleValidationError("The schedule proposal version did not match the current request.")
    if result.time_zone != request.time_zone:
        raise ScheduleValidationError("The schedule time zone did not match the user's selection.")
    if result.status == "needs_user_input":
        if result.events:
            raise ScheduleValidationError("A proposal needing user input cannot contain calendar events.")
        return result
    if result.missing_information:
        raise ScheduleValidationError("A ready schedule cannot report missing information.")

    tasks = {
        task["task_id"]: task
        for week in roadmap["weeks"]
        for task in week["tasks"]
    }
    if any(task_id not in tasks for item in result.uncovered_work for task_id in item.task_ids):
        raise ScheduleValidationError("Uncovered work must refer to current roadmap tasks.")
    zone = ZoneInfo(request.time_zone)
    roadmap_end = max(
        date.fromisoformat(week["end_date"])
        for week in roadmap["weeks"]
    )
    last_day = min(
        request.schedule_start_date + timedelta(weeks=request.selected_roadmap_weeks) - timedelta(days=1),
        roadmap_end,
    )
    windows = {}
    for window in request.availability:
        windows.setdefault(window.day_of_week, []).append(window)
    scheduled_hours = {task_id: 0.0 for task_id in tasks}
    ordered_events = []
    event_limit = request.preferred_session_minutes * 60

    if len(result.events) > 50:
        raise ScheduleValidationError("A schedule can contain at most 50 events.")
    for event in result.events:
        if len(event.task_ids) != 1 or event.task_ids[0] not in tasks:
            raise ScheduleValidationError("Each event must identify exactly one current roadmap task.")
        task_id = event.task_ids[0]
        local_start = event.start_at.astimezone(zone)
        local_end = event.end_at.astimezone(zone)
        if local_start.date() < request.schedule_start_date or local_end.date() > last_day:
            raise ScheduleValidationError("An event falls outside the selected scheduling period.")
        if local_start.weekday() != local_end.weekday():
            raise ScheduleValidationError("An event cannot cross midnight.")
        weekday = local_start.strftime("%A").lower()
        if not any(
            window.start_time <= local_start.time().replace(tzinfo=None)
            and local_end.time().replace(tzinfo=None) <= window.end_time
            for window in windows.get(weekday, [])
        ):
            raise ScheduleValidationError("An event falls outside the user's stated availability.")
        seconds = (event.end_at - event.start_at).total_seconds()
        if seconds > event_limit + 60:
            raise ScheduleValidationError("An event exceeds the preferred session length.")
        scheduled_hours[task_id] += seconds / 3600
        ordered_events.append((event.start_at.astimezone(timezone.utc), event.end_at.astimezone(timezone.utc)))

    ordered_events.sort(key=lambda interval: interval[0])
    for previous, current in zip(ordered_events, ordered_events[1:]):
        if current[0] < previous[1]:
            raise ScheduleValidationError("Proposed study sessions overlap.")

    for task_id, hours in scheduled_hours.items():
        if hours > tasks[task_id]["estimated_hours"] + 0.01:
            raise ScheduleValidationError("The proposal schedules more time than a roadmap task requires.")
    if not result.events:
        raise ScheduleValidationError("A ready schedule must contain at least one event.")
    return result
