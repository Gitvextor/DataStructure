"""
Charging station with queue and load pressure modeling.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional, TYPE_CHECKING, Tuple

import config

if TYPE_CHECKING:
    from .vehicle import Vehicle


class StationType(Enum):
    RS = "RECHARGING"
    BSS = "SWAPPING"


class ChargingStation:
    """Charging or swapping station with a limited number of service slots."""

    def __init__(
        self,
        station_id: int,
        node_id: int,
        station_type: StationType = StationType.RS,
        charging_rate: float = config.DEFAULT_CHARGING_RATE,
        num_slots: int = config.DEFAULT_NUM_SLOTS,
    ):
        self.id = station_id
        self.node_id = node_id
        self.type = station_type if isinstance(station_type, StationType) else StationType[str(station_type)]
        self.station_type = self.type.name
        self.charging_rate = float(charging_rate)
        self.num_slots = int(num_slots)

        self.queue: List[Tuple[float, float]] = []
        self.charging_vehicles: List[Tuple[float, "Vehicle", float, float]] = []
        self.total_vehicles_served = 0
        self.total_energy_dispensed = 0.0

    def _get_current_price_multiplier(self, current_time: float) -> float:
        hour = (current_time / 60.0) % 24.0
        for start, end in getattr(config, "ELECTRICITY_PEAK_HOURS", []):
            if start <= hour < end:
                return getattr(config, "PRICE_MULTIPLIER_PEAK", 1.0)
        for start, end in getattr(config, "ELECTRICITY_VALLEY_HOURS", []):
            if start <= hour < end:
                return getattr(config, "PRICE_MULTIPLIER_VALLEY", 1.0)
        return getattr(config, "PRICE_MULTIPLIER_FLAT", 1.0)

    def get_service_time(self, charge_amount: float) -> float:
        if self.type == StationType.BSS:
            return config.SWAP_TIME_FIXED
        return max(0.0, charge_amount) / max(self.charging_rate, 1e-6)

    def get_service_cost(self, charge_amount: float, current_time: float = 0.0) -> float:
        if self.type == StationType.BSS:
            return config.SWAP_COST_FIXED
        multiplier = self._get_current_price_multiplier(current_time)
        energy_cost = charge_amount * config.CHARGING_COST_PER_KWH * multiplier
        return energy_cost + config.CHARGING_TIPS

    def _next_available_time(self, current_time: float) -> float:
        self._update_status(current_time)
        if len(self.charging_vehicles) < self.num_slots:
            return current_time
        return min(item[0] for item in self.charging_vehicles)

    def get_waiting_time(self, current_time: float) -> float:
        return max(0.0, self._next_available_time(current_time) - current_time)

    def get_total_time(self, current_time: float, charge_amount: float) -> float:
        return self.get_waiting_time(current_time) + self.get_service_time(charge_amount)

    def book_charging_slot(self, arrival_time: float, charge_duration: float) -> Tuple[float, float]:
        start_time = self._next_available_time(arrival_time)
        finish_time = start_time + max(0.0, charge_duration)
        self.queue.append((start_time, finish_time))
        return start_time, finish_time

    def add_vehicle(self, vehicle: "Vehicle", charge_amount: float, current_time: float) -> Tuple[float, float]:
        service_time = self.get_service_time(charge_amount)
        start_time = self._next_available_time(current_time)
        finish_time = start_time + service_time
        money_cost = self.get_service_cost(charge_amount, start_time)
        self.charging_vehicles.append((finish_time, vehicle, charge_amount, money_cost))
        self.total_vehicles_served += 1
        return start_time, finish_time

    def remove_vehicle(self, vehicle_id: int, current_time: float):
        self._update_status(current_time)
        self.charging_vehicles = [item for item in self.charging_vehicles if item[1].id != vehicle_id]

    def _update_status(self, current_time: float):
        finished = [item for item in self.charging_vehicles if item[0] <= current_time]
        for finish_time, vehicle, amount, money_cost in finished:
            vehicle.charge(amount, money_cost)
            vehicle.status = vehicle.status.__class__.IDLE
            vehicle.current_station_id = None
            vehicle.current_charge_cost = 0.0
            self.total_energy_dispensed += amount
        self.charging_vehicles = [item for item in self.charging_vehicles if item[0] > current_time]
        self.queue = [item for item in self.queue if item[1] > current_time]

    def get_queue_length(self, current_time: float) -> int:
        self._update_status(current_time)
        active = max(0, len(self.charging_vehicles) - self.num_slots)
        return active + len(self.queue)

    def is_available(self, current_time: float) -> bool:
        self._update_status(current_time)
        return len(self.charging_vehicles) < self.num_slots

    def get_load_factor(self, current_time: float) -> float:
        self._update_status(current_time)
        return min(1.0, len(self.charging_vehicles) / max(self.num_slots, 1))

    def reset(self):
        self.queue = []
        self.charging_vehicles = []
        self.total_vehicles_served = 0
        self.total_energy_dispensed = 0.0

    def __repr__(self):
        return (
            f"ChargingStation(id={self.id}, node={self.node_id}, type={self.type.name}, "
            f"slots={self.num_slots}, active={len(self.charging_vehicles)})"
        )
