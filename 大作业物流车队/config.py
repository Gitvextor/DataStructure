"""
Global configuration for the EV fleet scheduling project.

The old version of this file accumulated many one-off patches and several
encoding issues. The public constant names are intentionally preserved so the
rest of the project can continue to import them without changing call sites.
"""

# =============================================================================
# Simulation
# =============================================================================
SIMULATION_DURATION = 480
TIME_STEP = 5
RANDOM_SEED = 42

# =============================================================================
# City / graph
# =============================================================================
CITY_SIZE = 50
NUM_ROAD_NODES = 24
EDGE_PROBABILITY = 0.28
GRAPH_NEIGHBOR_K = 4
ONE_WAY_STREET_COUNT = 3

# Ratio of charging stations inside the non-depot fixed nodes.
CHARGE_PILE_RATE = 0.35

# Held-out map profiles used to test whether the policy can transfer to
# unfamiliar city layouts.  Training can still use the default profile, while
# evaluation can deliberately switch to these profiles to stress the model.
MAP_PROFILES = {
    "default": {
        "city_size": CITY_SIZE,
        "num_road_nodes": NUM_ROAD_NODES,
        "graph_neighbor_k": GRAPH_NEIGHBOR_K,
        "one_way_street_count": ONE_WAY_STREET_COUNT,
    },
    "wide_sparse": {
        "city_size": 70,
        "num_road_nodes": 30,
        "graph_neighbor_k": 3,
        "one_way_street_count": 5,
    },
    "dense_core": {
        "city_size": 45,
        "num_road_nodes": 40,
        "graph_neighbor_k": 6,
        "one_way_street_count": 2,
    },
    "long_corridor": {
        "city_size": 90,
        "num_road_nodes": 32,
        "graph_neighbor_k": 3,
        "one_way_street_count": 8,
    },
}

# =============================================================================
# Vehicle
# =============================================================================
DEFAULT_MAX_BATTERY = 80.0
DEFAULT_MAX_CAPACITY = 260.0
DEFAULT_CONSUMPTION_RATE = 0.08
DEFAULT_SPEED = 48.0
VEHICLE_ACTIVATION_COST = 50.0

# =============================================================================
# Charging station
# =============================================================================
DEFAULT_NUM_SLOTS = 8
QUEUE_TIME_PENALTY_WEIGHT = 0.8
STATION_TYPE_RATIO = 0.30
DEFAULT_CHARGING_RATE = 1.2
SWAP_TIME_FIXED = 3.0
SWAP_COST_FIXED = 45.0
TIME_WASTE_PENALTY = 3.0

# =============================================================================
# Dynamic electricity pricing and congestion
# =============================================================================
ELECTRICITY_PEAK_HOURS = [(10, 12), (14, 19)]
ELECTRICITY_FLAT_HOURS = [(8, 10), (12, 14), (19, 24)]
ELECTRICITY_VALLEY_HOURS = [(0, 8)]

PRICE_MULTIPLIER_PEAK = 1.50
PRICE_MULTIPLIER_FLAT = 1.00
PRICE_MULTIPLIER_VALLEY = 0.38
CHARGING_TIPS = 1.2

PEAK_HOURS_ROADS = [(7, 9), (16, 18)]
PEAK_COEFFICIENT_ROADS = 1.35
ROAD_LEVELS = {
    "busy": {"coefficient": 1.25, "description": "busy"},
    "normal": {"coefficient": 1.00, "description": "normal"},
    "smooth": {"coefficient": 0.85, "description": "smooth"},
}
BUSY_THRESHOLD = 0.30
SMOOTH_THRESHOLD = 0.30

# =============================================================================
# Tasks
# =============================================================================
# 小白说明：
# - TASK_DEADLINE_BUFFER 是任务基础存活时间。180 分钟 = 3 小时。
# - 生成器会再叠加少量随机余量/路网距离余量，让远点任务不至于天然不公平。
# - COOP_TASK_PROBABILITY 是“偶尔出现超大任务”的概率，用来展示多车协同。
MIN_TASK_WEIGHT = 20.0
MAX_TASK_WEIGHT = 200.0
# 任务不是立刻死亡，而是在生成后约 3~4 小时内完成都算合理。
# 这里取 255 分钟，是为了兼顾“3 小时任务存活期”和远距离路网/充电排队的时间。
TASK_DEADLINE_BUFFER = 255.0

# 泊松到达强度：每个 5 分钟仿真步平均出现 0.20 个任务。
# large 24 小时预期约 55~60 个任务，既能体现全天电价/路况变化，
# 又不会把最近优先、最大优先、后悔值这些基线算法压到不公平。
TASK_GENERATION_RATE = 0.20
TASK_SERVICE_TIME = 4.0
COOP_TASK_PROBABILITY = 0.05
COOP_WEIGHT_MULTIPLIER_MIN = 1.05
COOP_WEIGHT_MULTIPLIER_MAX = 1.25
ALLOW_TASK_COOPERATION = True

# =============================================================================
# Cost / reward
# =============================================================================
COST_PER_KM = 2.0
CHARGING_COST_PER_KWH = 0.6072
DELAY_PENALTY_PER_MINUTE = 4.0
FAILURE_PENALTY = 500.0
EARLY_BONUS_PER_MINUTE = 0.5
VALUE_PER_KG = 0.6
SYNCHRONIZATION_PENALTY_RATE = 15.0

# =============================================================================
# RL environment
# =============================================================================
MIN_BATTERY_FOR_DEPARTURE = 20.0
MIN_LOAD_FOR_OUTBOUND = 1.0
BATTERY_SAFETY_MARGIN = 1.10
MAX_TASK_DEADLINE_BUFFER = 500.0
MAX_PENDING_TASKS_OBS = 50.0
RL_TOP_TASKS = 5
RL_TOP_STATIONS = 3
RL_ACTION_WAIT = 0
RL_ACTION_RETURN = RL_TOP_TASKS + RL_TOP_STATIONS + 1
RL_MAX_DECISIONS_PER_TICK = 40
RL_STAGNATION_LIMIT_TICKS = 36

# =============================================================================
# Experiment scales
# =============================================================================
SCALES = {
    "small": {
        # 小规模不是“跑几分钟看一眼”，而是按 6 小时窗口演示一个小城区早晚变化。
        "num_vehicles": 5,
        "num_stations": 5,
        "station_slots": 2,
        "num_tasks": 24,
        "duration": 360,
    },
    "medium": {
        # 中规模使用 12 小时窗口，能覆盖半天任务流和分时电价变化。
        "num_vehicles": 10,
        "num_stations": 8,
        "station_slots": 8,
        "num_tasks": 45,
        "duration": 720,
    },
    "large": {
        # 大规模使用完整 24 小时窗口，任务量明显超过 50，适合展示全天调度。
        "num_vehicles": 16,
        "num_stations": 12,
        "station_slots": 8,
        "num_tasks": 72,
        "duration": 1440,
    },
}

# =============================================================================
# Strategy names
# =============================================================================
STRATEGIES = ["NEAREST", "MAX_WEIGHT", "REGRET"]
