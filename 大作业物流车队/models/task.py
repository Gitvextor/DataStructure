"""
Delivery task model.

The original file mixed normal and cooperative tasks together without a clean
state model. The new version keeps the same public class names and methods,
while making cooperative completion explicit.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional, Set, Union


class TaskStatus(Enum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


TaskId = Union[int, str]


class Task:
    """A dynamic delivery request generated during simulation."""

    def __init__(
        self,
        task_id: TaskId,
        generation_time: float,
        location_node: int,
        weight: float,
        deadline: float,
        x: float = 0.0,
        y: float = 0.0,
    ):
        self.id: TaskId = task_id
        self.generation_time = float(generation_time)
        self.location_node = int(location_node)
        self.weight = float(weight)
        self.deadline = float(deadline)
        self.x = float(x)
        self.y = float(y)

        self.status = TaskStatus.PENDING
        self.assigned_vehicle: Optional[int] = None
        self.completion_time: Optional[float] = None
        self.assignment_time: Optional[float] = None

        self.delay = 0.0
        self.early_completion = 0.0

        self.parent_id: Optional[TaskId] = None
        self.shadow_tasks: List[TaskId] = []
        self.completed_shadows: Set[TaskId] = set()
        self.is_cooperative = False

    def is_pending(self) -> bool:
        return self.status == TaskStatus.PENDING

    def is_assigned(self) -> bool:
        return self.status in (TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS)

    def is_completed(self) -> bool:
        if self.is_cooperative and self.parent_id is None:
            return self.is_fully_completed()
        return self.status == TaskStatus.COMPLETED

    def is_failed(self) -> bool:
        return self.status == TaskStatus.FAILED

    def assign(self, vehicle_id: int, current_time: float):
        self.status = TaskStatus.ASSIGNED
        self.assigned_vehicle = vehicle_id
        self.assignment_time = float(current_time)

    def start(self):
        if self.status in (TaskStatus.PENDING, TaskStatus.ASSIGNED):
            self.status = TaskStatus.IN_PROGRESS

    def complete(self, completion_time: float):
        self.status = TaskStatus.COMPLETED
        self.completion_time = float(completion_time)
        if completion_time > self.deadline:
            self.delay = completion_time - self.deadline
            self.early_completion = 0.0
        else:
            self.delay = 0.0
            self.early_completion = self.deadline - completion_time

    def fail(self, current_time: float):
        self.status = TaskStatus.FAILED
        self.completion_time = float(current_time)
        self.delay = max(0.0, current_time - self.deadline)
        self.early_completion = 0.0

    def get_time_remaining(self, current_time: float) -> float:
        return max(0.0, self.deadline - current_time)

    def is_urgent(self, current_time: float, threshold: float = 30.0) -> bool:
        return self.get_time_remaining(current_time) <= threshold

    def assign_shadow_task(self, shadow_task_id: TaskId):
        if shadow_task_id not in self.shadow_tasks:
            self.shadow_tasks.append(shadow_task_id)

    def mark_shadow_completed(self, shadow_task_id: TaskId, completion_time: float):
        self.completed_shadows.add(shadow_task_id)
        if self.is_fully_completed():
            self.complete(completion_time)

    def is_fully_completed(self) -> bool:
        if not self.shadow_tasks:
            return self.status == TaskStatus.COMPLETED
        return len(self.completed_shadows) == len(self.shadow_tasks)

    def __repr__(self) -> str:
        return (
            f"Task(id={self.id}, node={self.location_node}, weight={self.weight:.1f}, "
            f"deadline={self.deadline:.1f}, status={self.status.value})"
        )
