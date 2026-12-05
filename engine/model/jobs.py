"""Job templates: work NPCs can give the player, as data.

A job template names a *kind* the engine knows how to track — kill someone,
fetch items, deliver a package, reach a place, recover a stash — and the content
around it: who it targets, what it pays, what the giver says. The engine fills
in the specifics from the live world when the job is offered, so "Bounty:
{target}" names a bandit who is actually walking around right now.

Story is built from the same parts. ``once`` and ``requires`` chain jobs into a
storyline, and ``ending`` makes completing one finish the game.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from ..content import schema as s
from ..errors import ContentError

JOB_KINDS = ("kill", "fetch", "deliver", "visit", "stash")

JOB_KEYS = (
    "id", "kind", "title", "text", "done_text", "reward", "renown", "favor",
    "time_limit", "target_factions", "target_templates", "items", "count",
    "item", "to_tags", "to", "loot_table", "once", "requires", "ending", "story",
    "weight", "excludes", "complete_on_arrival",
)


@dataclass(frozen=True)
class JobTemplate:
    id: str
    kind: str
    title: str
    text: str
    done_text: str = ""
    reward: tuple[int, int] = (0, 0)
    renown: int = 0
    favor: int = 0
    time_limit: int = 0
    target_factions: tuple[str, ...] = ()
    target_templates: tuple[str, ...] = ()
    items: tuple[str, ...] = ()
    count: tuple[int, int] = (1, 1)
    item: str | None = None
    to_tags: tuple[str, ...] = ()
    to: tuple[str, str] | None = None  # (map id, location id)
    loot_table: str | None = None
    once: bool = False
    requires: tuple[str, ...] = ()
    ending: str | None = None
    story: bool = False
    weight: float = 1.0
    excludes: tuple[str, ...] = ()
    complete_on_arrival: bool = False


def parse_jobs(raw: Mapping, path: str) -> dict[str, JobTemplate]:
    jobs: dict[str, JobTemplate] = {}
    for index, entry in enumerate(s.get_list(raw, "jobs", path)):
        entry_path = s.sub(s.sub(path, "jobs"), index)
        entry = s.obj(entry, entry_path)
        job_id = s.get_id(entry, "id", entry_path)
        where = f"{path}.jobs[{job_id}]"

        unexpected = s.unknown_keys(entry, JOB_KEYS, where)
        if unexpected:
            raise ContentError(
                "unrecognised field(s): " + ", ".join(unexpected)
                + f"; supported fields are: {', '.join(JOB_KEYS)}",
                where,
            )
        kind = s.get_id(entry, "kind", where)
        if kind not in JOB_KINDS:
            raise ContentError(
                f"unknown job kind '{kind}'; supported kinds are: {', '.join(JOB_KINDS)}", where
            )

        to = None
        if "to" in entry:
            block = s.get_dict(entry, "to", where)
            to = (s.get_id(block, "map", s.sub(where, "to")), s.get_id(block, "location", s.sub(where, "to")))

        job = JobTemplate(
            id=job_id,
            kind=kind,
            title=s.get_str(entry, "title", where, job_id.replace("_", " ").title()),
            text=s.get_str(entry, "text", where, ""),
            done_text=s.get_str(entry, "done_text", where, ""),
            reward=s.get_range(entry, "reward", where, (0, 0)),
            renown=s.get_int(entry, "renown", where, 0),
            favor=s.get_int(entry, "favor", where, 0),
            time_limit=s.get_int(entry, "time_limit", where, 0),
            target_factions=tuple(s.get_id_list(entry, "target_factions", where)),
            target_templates=tuple(s.get_id_list(entry, "target_templates", where)),
            items=tuple(s.get_id_list(entry, "items", where)),
            count=s.get_range(entry, "count", where, (1, 1)),
            item=s.get_id(entry, "item", where, None),
            to_tags=tuple(s.get_id_list(entry, "to_tags", where)),
            to=to,
            loot_table=s.get_id(entry, "loot_table", where, None),
            once=s.get_bool(entry, "once", where, False),
            requires=tuple(s.get_id_list(entry, "requires", where)),
            ending=s.get_str(entry, "ending", where, None),
            story=s.get_bool(entry, "story", where, False),
            weight=s.get_number(entry, "weight", where, 1.0),
            excludes=tuple(s.get_id_list(entry, "excludes", where)),
            complete_on_arrival=s.get_bool(entry, "complete_on_arrival", where, False),
        )

        problems = {
            "kill": not (job.target_factions or job.target_templates)
            and "a kill job needs target_factions or target_templates",
            "fetch": not job.items and "a fetch job needs items",
            "deliver": not job.item and "a deliver job needs the package 'item'",
            "visit": not (job.to or job.to_tags) and "a visit job needs 'to' or 'to_tags'",
            "stash": not job.loot_table and "a stash job needs a loot_table",
        }
        if problems[kind]:
            raise ContentError(problems[kind], where)
        if kind == "deliver" and not (job.to or job.to_tags):
            raise ContentError("a deliver job needs 'to' or 'to_tags'", where)
        jobs[job_id] = job
    return jobs
