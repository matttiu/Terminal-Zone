"""The job board: turning job templates into live work, and tracking it.

Offers are generated per giver from the world as it stands: a bounty names an
NPC who is alive right now, a delivery points at a real market, a stash sits at
a real place. Each tick the board checks active jobs against the world and
marks them ready, done or failed.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from ..model.items import Item
from ..model.jobs import JobTemplate
from ..sim.actors import Npc

OFFERED, ACTIVE, READY, DONE, FAILED = "offered", "active", "ready", "done", "failed"

# How many offers a giver has on the board at once, and how often they change.
# Engine pacing rather than world content: a giver with a dozen open contracts
# is a menu, not a person.
OFFERS_PER_GIVER = 3
REFRESH_TURNS = 60

_ids = itertools.count(1)


@dataclass
class Job:
    template: JobTemplate
    giver_template: str
    giver_name: str
    giver_faction: str
    map_id: str
    reward: int
    title: str
    text: str
    state: str = OFFERED
    uid: int = field(default_factory=lambda: next(_ids))
    deadline: int = 0
    target_uid: int | None = None
    target_name: str = ""
    item_id: str | None = None
    count: int = 0
    destination: tuple[str, str] | None = None  # (map id, location id)
    package: Item | None = None
    stash: list[Item] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return self.template.kind

    @property
    def is_open(self) -> bool:
        return self.state in (ACTIVE, READY)


@dataclass
class Guidance:
    """The way to the tracked job's goal from where the player stands."""

    job: Job
    goal: object          # Location
    next_step: object     # Location, or None when already there
    moves: int
    map_target: object    # the goal, or the border on this map that leads to it


class JobBoard:
    def __init__(self) -> None:
        self.jobs: list[Job] = []
        self.completed: set[str] = set()
        self._offers: dict[str, tuple[int, list[Job]]] = {}
        self.tracked: int | None = None  # uid of the job the map guides you to
        self.tracking = True             # 'track off' hides the guidance

    # --- views ---
    def active(self) -> list[Job]:
        return [job for job in self.jobs if job.is_open]

    def for_giver(self, npc: Npc) -> list[Job]:
        return [job for job in self.active() if job.giver_template == npc.template.id]

    # --- offering ---
    def offers(self, npc: Npc, engine) -> list[Job]:
        """What this giver has on offer now, regenerating stale boards."""
        key = npc.template.id
        stamp, current = self._offers.get(key, (-REFRESH_TURNS - 1, []))
        current = [job for job in current if job.state == OFFERED]
        if engine.turn - stamp >= REFRESH_TURNS or not current:
            current = self._generate(npc, engine)
            self._offers[key] = (engine.turn, current)
        else:
            self._offers[key] = (stamp, current)
        return current

    def _eligible(self, template: JobTemplate) -> bool:
        if template.once and (
            template.id in self.completed
            or any(job.template.id == template.id and job.state != FAILED for job in self.jobs)
        ):
            return False
        taken = self.completed | {job.template.id for job in self.jobs if job.is_open}
        if any(other in taken for other in template.excludes):
            return False
        return all(required in self.completed for required in template.requires)

    def _generate(self, npc: Npc, engine) -> list[Job]:
        content = engine.content
        templates = [content.jobs[job_id] for job_id in npc.template.jobs if job_id in content.jobs]
        templates = [t for t in templates if self._eligible(t)]
        story = [t for t in templates if t.story]
        rest = [t for t in templates if not t.story]

        chosen: list[JobTemplate] = list(story)
        pool = list(rest)
        while pool and len(chosen) < OFFERS_PER_GIVER + len(story):
            pick = engine.rng.weighted([(t, t.weight) for t in pool])
            if pick is None:
                break
            pool.remove(pick)
            chosen.append(pick)

        made = []
        for template in chosen:
            job = self._instantiate(template, npc, engine)
            if job is not None:
                made.append(job)
        return made

    def _instantiate(self, template: JobTemplate, giver: Npc, engine) -> Job | None:
        rng = engine.rng
        content = engine.content
        zone = content.zone(giver.map_id)
        job = Job(
            template=template,
            giver_template=giver.template.id,
            giver_name=giver.name,
            giver_faction=giver.faction,
            map_id=giver.map_id,
            reward=round(rng.randint(*template.reward) * engine.difficulty.rewards),
            title=template.title,
            text=template.text,
        )
        fields = {"giver": giver.name, "reward": str(job.reward)}

        if template.kind == "kill":
            targets = [
                npc for npc in engine.npcs
                if npc.alive and not npc.template.unique
                and (npc.faction in template.target_factions or npc.template.id in template.target_templates)
            ]
            local = [npc for npc in targets if npc.map_id == giver.map_id]
            target = rng.choice(local or targets)
            if target is None:
                return None
            job.target_uid = target.uid
            job.target_name = target.display_name
            fields.update(target=target.display_name, place=target.location.name if target.location else "?")
        elif template.kind == "fetch":
            job.item_id = rng.choice(list(template.items))
            job.count = rng.randint(*template.count)
            fields.update(item=content.item_def(job.item_id).name, count=str(job.count))
        else:
            destination = self._destination(template, zone, giver, engine)
            if destination is None:
                return None
            job.destination = (destination.map_id, destination.id)
            fields.update(place=destination.name, region=content.zone(destination.map_id).name)
            if template.kind == "deliver":
                job.item_id = template.item
                fields.update(item=content.item_def(template.item).name)

        job.title = _fill(template.title, fields)
        job.text = _fill(template.text, fields)
        return job

    def _destination(self, template: JobTemplate, zone, giver: Npc, engine):
        content = engine.content
        if template.to is not None:
            return content.zone(template.to[0]).get(template.to[1])
        candidates = [
            loc for other in content.maps.values() for loc in other.with_any_tag(template.to_tags)
            if loc is not giver.location
        ]
        local = [loc for loc in candidates if loc.map_id == giver.map_id]
        return engine.rng.choice(local or candidates)

    # --- taking work ---
    def accept(self, job: Job, engine) -> list[str]:
        """Start a job. Returns lines to tell the player."""
        player = engine.player
        job.state = ACTIVE
        if job.template.time_limit > 0:
            job.deadline = engine.turn + job.template.time_limit
        self.jobs.append(job)
        current = self.tracked_job()
        if current is None or job.template.story or not current.template.story:
            self.tracked = job.uid
        for stamp, offers in self._offers.values():
            if job in offers:
                offers.remove(job)
        lines = [f"Job taken: {job.title}."]
        if job.kind == "deliver":
            package = engine.content.make_item(job.item_id)
            job.package = package
            if not player.inventory.add(package):
                player.location.ground_items.append(package)
                lines.append(f"You can't carry the {package.name}; it's at your feet.")
            else:
                lines.append(f"You take the {package.name}.")
        if job.kind == "stash":
            for _ in range(engine.rng.randint(*job.template.count)):
                item = engine.content.roll_loot(job.template.loot_table, engine.rng)
                if item is not None:
                    job.stash.append(item)
        return lines

    def abandon(self, job: Job) -> None:
        job.state = FAILED

    # --- tracking ---
    def update(self, engine) -> list[str]:
        """Check every open job against the world. Returns news for the player."""
        news: list[str] = []
        player = engine.player
        living = {npc.uid for npc in engine.npcs}
        for job in self.active():
            if job.deadline and engine.turn > job.deadline and job.state == ACTIVE:
                job.state = FAILED
                news.append(f"Job failed: {job.title}. You ran out of time.")
                continue
            if job.state != ACTIVE:
                continue
            if job.kind == "kill" and job.target_uid not in living:
                job.state = READY
                news.append(f"{job.target_name} is dead. Collect from {job.giver_name}.")
            elif job.kind == "visit" and self._at(player, job):
                if job.template.ending or job.template.complete_on_arrival:
                    # Reaching the place is the whole point; nobody to report
                    # back to.
                    news.extend(self._pay(job, engine))
                else:
                    job.state = READY
                    news.append(f"You've reached the place. Report back to {job.giver_name}.")
            elif job.kind == "deliver" and self._at(player, job):
                if job.package is not None and job.package in player.inventory.items:
                    player.inventory.remove(job.package)
                    news.extend(self._pay(job, engine))
        engine.job_news.extend(news)
        return news

    def _at(self, player, job: Job) -> bool:
        return job.destination == (player.map_id, player.location_id)

    def search_stash(self, engine) -> list[Item] | None:
        """Called when the player searches a node: recover any stash hidden there."""
        player = engine.player
        for job in self.active():
            if job.kind == "stash" and job.state == ACTIVE and self._at(player, job):
                found = list(job.stash)
                job.stash.clear()
                for item in found:
                    if not player.inventory.add(item):
                        player.location.ground_items.append(item)
                job.state = DONE
                self.completed.add(job.template.id)
                self._reward(job, engine)
                return found
        return None

    def turn_in(self, giver: Npc, engine) -> list[str]:
        """Hand in everything this giver is waiting on. Returns lines to show."""
        lines: list[str] = []
        player = engine.player
        for job in self.for_giver(giver):
            if job.kind == "fetch":
                if player.inventory.count_of(job.item_id) >= job.count:
                    player.inventory.consume(job.item_id, job.count)
                    lines.extend(self._pay(job, engine))
            elif job.state == READY:
                lines.extend(self._pay(job, engine))
        return lines

    def _pay(self, job: Job, engine) -> list[str]:
        job.state = DONE
        self.completed.add(job.template.id)
        lines = [f"Job done: {job.title}."]
        if job.template.done_text:
            lines.append(job.template.done_text)
        lines.extend(self._reward(job, engine))
        if job.template.ending:
            engine.ending = job.template.ending
        return lines

    def _reward(self, job: Job, engine) -> list[str]:
        player = engine.player
        lines = []
        if job.reward:
            player.money += job.reward
            lines.append(f"+{job.reward} {engine.balance.economy.currency_name}")
        if job.template.renown:
            player.renown += job.template.renown
        if job.template.favor:
            raised = engine.content.factions.record_player_favor(
                job.giver_faction, job.template.favor, player.faction
            )
            if raised:
                lines.append(f"The {engine.content.factions.name_of(job.giver_faction)} think better of you.")
        return lines

    # --- guidance ---
    def tracked_job(self) -> Job | None:
        """The job the map points at: the one picked with 'track', else the
        first open story job, else the newest open job."""
        if not getattr(self, "tracking", True):
            return None
        active = self.active()
        chosen = next((job for job in active if job.uid == getattr(self, "tracked", None)), None)
        if chosen is not None:
            return chosen
        story = [job for job in active if job.template.story]
        if story:
            return story[0]
        return active[-1] if active else None

    def goal(self, job: Job, engine):
        """Where the job wants the player to go right now, or None."""
        player = engine.player
        report_back = job.state == READY or (
            job.kind == "fetch" and player.inventory.count_of(job.item_id) >= job.count
        )
        if report_back:
            giver = next(
                (npc for npc in engine.npcs
                 if npc.alive and npc.template.id == job.giver_template and npc.location is not None),
                None,
            )
            return giver.location if giver else None
        if job.kind == "kill":
            target = next((npc for npc in engine.npcs if npc.uid == job.target_uid and npc.alive), None)
            return target.location if target else None
        if job.kind == "fetch" or job.destination is None:
            return None
        zone = engine.content.zone(job.destination[0])
        return zone.get(job.destination[1])

    def guidance(self, engine) -> "Guidance | None":
        """Which way to go for the tracked job, worked out from where the player stands."""
        job = self.tracked_job()
        player = engine.player
        if job is None or player.location is None:
            return None
        goal = self.goal(job, engine)
        if goal is None:
            return None
        cache = getattr(self, "_route_cache", None)
        key = (job.uid, goal.map_id, goal.id, player.map_id, player.location_id)
        if cache is not None and cache[0] == key:
            return cache[1]
        route = engine.content.route(player.location, goal)
        found = None
        if route is not None:
            on_this_map = [loc for loc in route if loc.map_id == player.map_id]
            found = Guidance(
                job=job,
                goal=goal,
                next_step=route[1] if len(route) > 1 else None,
                moves=len(route) - 1,
                map_target=on_this_map[-1],
            )
        self._route_cache = (key, found)
        return found

    def guide_text(self, guidance: "Guidance", engine) -> str:
        """'next: Potato Fields, 3 moves away' for the journal and the header."""
        if guidance.moves == 0:
            return "you're there"
        step = guidance.next_step
        if step.map_id != engine.player.map_id:
            name = f"across the border to {engine.content.zone(step.map_id).name}"
        else:
            name = step.name
        moves = "1 move away" if guidance.moves == 1 else f"{guidance.moves} moves away"
        return f"next: {name}, {moves}"

    # --- describing ---
    def objective(self, job: Job, engine) -> str:
        """One line saying what is left to do."""
        content = engine.content
        if job.state == READY:
            return f"Report to {job.giver_name}."
        if job.kind == "kill":
            target = next((npc for npc in engine.npcs if npc.uid == job.target_uid), None)
            where = f", last seen at {target.location.name}" if target and target.location else ""
            return f"Kill {job.target_name}{where}."
        if job.kind == "fetch":
            have = engine.player.inventory.count_of(job.item_id)
            name = content.item_def(job.item_id).name
            return f"Bring {job.count} {name} to {job.giver_name} ({have}/{job.count})."
        place = self.place_name(job, engine)
        if job.kind == "deliver":
            return f"Take the {content.item_def(job.item_id).name} to {place}."
        if job.kind == "visit":
            return f"Reach {place}."
        return f"Search {place} for the stash."

    def place_name(self, job: Job, engine) -> str:
        if job.destination is None:
            return "?"
        zone = engine.content.zone(job.destination[0])
        location = zone.get(job.destination[1])
        name = location.name if location else job.destination[1]
        if job.destination[0] != engine.player.map_id:
            return f"{name} ({zone.name})"
        return name


def _fill(template: str, fields: dict[str, str]) -> str:
    out = template
    for key, value in fields.items():
        out = out.replace("{" + key + "}", value)
    return out
