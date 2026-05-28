"""
Task generation utilities.
"""

from __future__ import annotations

from typing import List, Optional

import numpy as np

import config
from models.graph import CityGraph
from models.task import Task


class TaskGenerator:
    """Generate dynamic logistics tasks on top of the road graph."""

    def __init__(
        self,
        graph: CityGraph,
        generation_rate: Optional[float] = None,
        random_seed: Optional[int] = None,
    ):
        self.graph = graph
        self.generation_rate = generation_rate or config.TASK_GENERATION_RATE
        self.rng = np.random.default_rng(random_seed if random_seed is not None else config.RANDOM_SEED)
        self.next_task_id = 1

    def generate_tasks(
        self,
        current_time: float = 0.0,
        time_step: float = 1.0,
        num_tasks: Optional[int] = None,
        **kwargs,
    ) -> List[Task]:
        if "start_time" in kwargs:
            current_time = kwargs["start_time"]
        if "step" in kwargs:
            time_step = kwargs["step"]

        if num_tasks is None:
            lam = self.generation_rate * (time_step / max(config.TIME_STEP, 1e-6))
            num_tasks = int(self.rng.poisson(lam))

        return [self._create_random_task(current_time) for _ in range(num_tasks)]

    def _sample_weight(self) -> float:
        if self.rng.random() < config.COOP_TASK_PROBABILITY:
            low = config.DEFAULT_MAX_CAPACITY * config.COOP_WEIGHT_MULTIPLIER_MIN
            high = config.DEFAULT_MAX_CAPACITY * config.COOP_WEIGHT_MULTIPLIER_MAX
            return float(self.rng.uniform(low, high))
        return float(self.rng.uniform(config.MIN_TASK_WEIGHT, config.MAX_TASK_WEIGHT))

    def _create_random_task(self, current_time: float) -> Task:
        x = float(self.rng.uniform(0, self.graph.city_size))
        y = float(self.rng.uniform(0, self.graph.city_size))
        location_node = self.graph.add_task_location(x, y, current_time=current_time)
        weight = self._sample_weight()

        # A fair unseen-map test should not punish the policy just because the
        # city is physically larger or the road graph is deliberately sparser.
        # We therefore scale the task time window with map diameter and add a
        # graph-shortest-path baseline from the depot to the task.  This keeps
        # deadline difficulty comparable when testing unfamiliar layouts such
        # as long corridors or sparse suburbs.
        map_time_scale = np.clip(self.graph.city_size / max(config.CITY_SIZE, 1e-6), 0.85, 1.80)
        depot_path = self.graph.find_shortest_path(self.graph.depot_id, location_node)
        depot_travel_time = depot_path["travel_time"] if depot_path else 0.0
        deadline = current_time + (
            config.TASK_DEADLINE_BUFFER + float(self.rng.exponential(30.0))
        ) * float(map_time_scale) + 1.5 * float(depot_travel_time)

        task = Task(
            task_id=self.next_task_id,
            generation_time=current_time,
            location_node=location_node,
            weight=weight,
            deadline=deadline,
            x=x,
            y=y,
        )
        self.next_task_id += 1
        return task

    def generate_batch(
        self,
        num_tasks: int,
        start_time: float = 0.0,
        end_time: Optional[float] = None,
    ) -> List[Task]:
        if end_time is None:
            end_time = config.SIMULATION_DURATION

        tasks: List[Task] = []
        for _ in range(num_tasks):
            current_time = float(self.rng.uniform(start_time, end_time))
            tasks.append(self._create_random_task(current_time))

        tasks.sort(key=lambda task: task.generation_time)
        return tasks

    def reset(self):
        self.next_task_id = 1
