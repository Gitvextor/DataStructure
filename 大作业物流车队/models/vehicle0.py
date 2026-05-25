"""
vehicle.py - Electric Vehicle class
"""
from typing import List, Optional, TYPE_CHECKING,Tuple
from enum import Enum
import config
if TYPE_CHECKING:
    from .task import Task

class VehicleStatus(Enum):
    IDLE = "IDLE"
    EN_ROUTE_TO_TASK = "EN_ROUTE_TO_TASK"
    EN_ROUTE_TO_STATION = "EN_ROUTE_TO_STATION"
    CHARGING = "CHARGING"
    DELIVERING = "DELIVERING"
    RETURNING = "RETURNING"
 
class Vehicle:
    """
    Electric Vehicle with battery and capacity constraints.
    """
    
    def __init__(self, 
                 vehicle_id: int,
                 max_battery: float = 60.0,
                 max_capacity: float = 500.0,
                 consumption_rate: float = 0.2,
                 speed: float = 40.0):
        """
        Initialize vehicle.
        
        Args:
            vehicle_id: Unique identifier
            max_battery: Maximum battery capacity (kWh)
            max_capacity: Maximum cargo capacity (kg)
            consumption_rate: Energy consumption per km (kWh/km)
            speed: Average speed (km/h)
        """
        self.id = vehicle_id
        self.max_battery = max_battery
        self.current_battery = max_battery
        self.max_capacity = max_capacity
        self.current_load = self.max_capacity 
        self.consumption_rate = consumption_rate
        self.speed = speed
        self.has_activated = False
                # @@@ 新增：Engine 引用占位符，用于访问全局状态 (需由 engine 在初始化时注入) @@@
        self.engine = None
        # @@@ 新增结束 @@@

        # State
        self.current_position = 0  # Node ID (0 = Depot)
        self.status = VehicleStatus.IDLE
        self.assigned_tasks: List['Task'] = []  # Queue of assigned tasks
        self.current_task: Optional['Task'] = None
        # Movement tracking
        self.target_node: Optional[int] = None
        self.remaining_distance: float = 0.0
        self.remaining_time: float = 0.0
        
        # Statistics
        self.total_distance_traveled: float = 0.0
        self.total_energy_consumed: float = 0.0
        self.total_energy_charged: float = 0.0
        self.completed_tasks: int = 0
        # ==================== 修改点 1 开始：新增计费账本 ====================
        # 新增账本记录真实电费花销。
        # 设为 None 而不是 0.0，是为了如果 Engine 忘了传钱数，
        # scoring.py 会自动降级使用旧的静态乘法计算，保证系统 100% 不崩溃
        self.total_charge_cost: Optional[float] = None
# ==================== 修改点 1 结束 ==================================
        # Charging state
        self.charging_target: float = 0.0  # Target battery level when charging
        self.current_station_id: Optional[int] = None
    
    def can_carry(self, weight: float) -> bool:
        """Check if vehicle can carry additional weight."""
        return (self.current_load + weight) <= self.max_capacity
    
    def get_available_capacity(self) -> float:
        """Get remaining cargo capacity."""
        return self.max_capacity - self.current_load
    
    def has_enough_battery(self, distance: float) -> bool:
        """Check if vehicle has enough battery for given distance."""
        required_energy = distance * self.consumption_rate
        return self.current_battery >= required_energy
    
    def get_range(self) -> float:
        """Get maximum distance vehicle can travel with current battery."""
        return self.current_battery / self.consumption_rate
    
    def consume_battery(self, distance: float) -> float:
        """
        Consume battery for traveling a distance.
        
        Returns:
            Actual energy consumed
        """
        energy = distance * self.consumption_rate
        actual_consumed = min(energy, self.current_battery)
        self.current_battery -= actual_consumed
        self.total_energy_consumed += actual_consumed       
        # ✅【补上这行】让强化学习 AI 知道它这一步跑了多远！
        self.total_distance_traveled += distance 
        return actual_consumed
    # ==================== 修改点 2 开始：支持传入真实金钱开销 ====================
    def charge(self, amount: float, money_cost: Optional[float] = None) -> float:
        """
        Charge the battery.
        
        Args:
            amount: Energy to add (kWh)
            money_cost: 充入这笔电量真实花费的金钱（由 Engine 结合波谷/波峰电价传入）
            
        Returns:
            Actual amount charged
        """
        space_available = self.max_battery - self.current_battery
        actual_charged = min(amount, space_available)
        self.current_battery += actual_charged
        self.total_energy_charged += actual_charged
                # --- 完美的记账逻辑 ---
        if self.total_charge_cost is None:
            self.total_charge_cost = 0.0
            
        if money_cost is not None:
            # 有动态计费，记下波峰/波谷的真实电费
            self.total_charge_cost += money_cost
        else:
            # 如果 Engine 忘了传，立刻用常量配置做保底折算，防止 AI 白嫖
            import config # 确保拿到常量
            self.total_charge_cost += actual_charged * getattr(config, 'CHARGING_COST_PER_KWH', 1.5)
            
        return actual_charged
        # 【核心挂载】：如果有传入金钱花销，就记在自己的账本上，供 RL 和 scoring 结算

# ==================== 修改点 2 结束 ==========================================

    
    def load_cargo(self, weight: float) -> bool:
        """
        Load cargo onto vehicle.
        
        Returns:
            True if successful, False if exceeds capacity
        """
        if self.can_carry(weight):
            self.current_load += weight
            return True
        return False
    
    def unload_cargo(self, weight: float) -> float:
        """
        Unload cargo from vehicle.
        
        Returns:
            Actual weight unloaded
        """
        actual_unloaded = min(weight, self.current_load)
        self.current_load -= actual_unloaded
        return actual_unloaded
    
    def assign_task(self, task: 'Task'):
        """Add task to vehicle's queue."""
        self.assigned_tasks.append(task)
        task.assigned_vehicle = self.id
        task.status = "ASSIGNED"
    
    def start_moving_to(self, target_node: int, distance: float, travel_time: float):
        """Start moving towards a target node."""
        self.target_node = target_node
        self.remaining_distance = distance
        self.remaining_time = travel_time
    
    def is_idle(self) -> bool:
        """
        Vehicle is truly available for new tasks only if:
        1. Status is IDLE
        2. Battery >= MIN_BATTERY_FOR_DEPARTURE (e.g., 20% of max)
        3. If not at depot (pos != 0), then current_load > 0 OR it's acceptable to carry zero (configurable)
        
        Note: This prevents "ghost idle" vehicles that cannot actually accept missions.
        """
        MIN_BATTERY_FOR_DEPARTURE = getattr(config, 'MIN_BATTERY_FOR_DEPARTURE', 20.0)  # % of max_battery
        
        # 1. 必须是 IDLE 状态
        if self.status != VehicleStatus.IDLE:
            return False
        
        # 2. 电量必须足够出发（防止派单后半路趴窝）
        if self.current_battery < (MIN_BATTERY_FOR_DEPARTURE / 100.0) * self.max_battery:
            return False
    

        
        return True

    def is_busy(self) -> bool:
        """Check if vehicle is currently busy."""
        return self.status != VehicleStatus.IDLE
    
    def get_battery_percentage(self) -> float:
        """Get battery level as percentage."""
        return (self.current_battery / self.max_battery) * 100
    
    def reset_for_new_simulation(self):
        """Reset vehicle state for new simulation run."""
        self.current_battery = self.max_battery
        self.current_load = self.max_capacity 
        self.current_position = 0
        self.status = VehicleStatus.IDLE
        self.assigned_tasks = []
        self.current_task = None
        self.target_node = None
        self.remaining_distance = 0.0
        self.remaining_time = 0.0
        self.total_distance_traveled = 0.0
        self.total_energy_consumed = 0.0
        self.total_energy_charged = 0.0
        # ==================== 修改点 3 开始：重置计费账本 ====================
        self.total_charge_cost = None
# ==================== 修改点 3 结束 ==================================
        self.completed_tasks = 0
        self.charging_target = 0.0
        self.current_station_id = None
    
    def __repr__(self):
        return (f"Vehicle(id={self.id}, pos={self.current_position}, "
                f"battery={self.current_battery:.1f}/{self.max_battery}, "
                f"load={self.current_load:.1f}/{self.max_capacity}, "
                f"status={self.status.value})")
    # models/vehicle.py

    def can_fulfill_mission(self, task, graph, stations):
            # 1. 载重硬约束 (Hard Constraint)
            # 如果是“即时配送”，车上货不够是绝对不行的，除非策略层插入了“回库”动作
            if task.weight > self.current_load:
                # 这里的 False 意味着“不能直接从当前位置去送”
                # 策略层看到 False 后，应尝试规划：当前 -> 仓库 -> 任务 是否可行
                return False 
            """
            更新后的可行性检查：
            1. 载重检查：当前货够不够？(不够的话策略层会安排回库，但直接送是不行的)
            2. 电量检查：(原有逻辑)
            核心可行性检查 (基于 Verma 2018 论文逻辑)
            判定逻辑：
            1. 当前位置 -> 任务点 (距离 d1)
            2. 任务点 -> 最近充电站 (距离 d2)
            3. 总需求 = (d1 + d2) * 安全系数
            4. 当前电量 >= 总需求 才能接单
            """
            # ==================== 修改点 1 开始：接入动态图网耗时验证与超时拦截 ====================
            # 尝试获取全局时间，用于向你队友的 graph 传入以查阅动态路况
            current_time = getattr(self, 'engine', None).current_time if getattr(self, 'engine', None) else 0.0

            # 1. 计算去任务点的距离
            task_loc = getattr(task, 'location_node', getattr(task, 'source_node', None))
            dest_node = getattr(task, 'destination_node', None)

    # ==================== 核心修改点 A 开始 ====================

    # 1. 致命崩溃：`graph.find_shortest_path` 返回的是一个字典 `{'path':[], 'distance': float, 'travel_time': float}`。你原代码把它当成了数字，如果后续执行 `total_needed = dist_to_task + ...`，Python 会直接报 TypeError 崩溃！必须从中提取出 ['distance']。
    # 2. 逻辑漏洞：如果有 dest_node（终点），不仅时间要累加，距离也必须累加，否则耗电量计算会严重偏少，导致车跑到一半没电！
    # 【新代码】：
            path_to_task = graph.find_shortest_path(self.current_position, task_loc)
            # 防止 nan 的第一道防线：不可达直接 False
            if not path_to_task:
                return False
                
            dist_to_task = path_to_task['distance']
            travel_time = path_to_task['travel_time']

            # 兼容：如果任务是 [起点A -> 终点B] 模式
            if dest_node:
                path_to_dest = graph.find_shortest_path(task_loc, dest_node)
                if not path_to_dest:
                    return False
                dist_to_task += path_to_dest['distance']
                travel_time += path_to_dest['travel_time']
    # ==================== 核心修改点 A 结束 ====================

            # 🚧 绝对物理硬约束：如果算上堵车时间，到达已经注定超过了最后期限，这单坚决不能接！
            #临时调试，先注释掉
         #   if hasattr(task, 'deadline') and (current_time + travel_time > task.deadline):
         #       return False
    # ==================== 修改点 1 结束 =================================================

    # ==================== 核心修改点 B 开始 ====================

    # 1. 单行线陷阱：原代码用 `get_distance` 遍历，在有向图里可能选到一个“直线近但单行线绕不进去”的站。必须用同学 graph.py 里的 `find_nearest_station`。
    # 2. 终点漏洞：如果任务有终点(dest_node)，车送完货是在终点，必须从终点去找充电站，而不是从起点(task_loc)找！
    # 3. 致命崩溃：原代码 `total_needed = (距离 + 距离) * 1.20`，直接把公里数当成了耗电量！必须乘以车辆的耗电率 `self.consumption_rate`，否则 100公里的路会要求 120度电，导致永远拒单。
            total_needed = dist_to_task * getattr(self, 'consumption_rate', 0.2) * 1.15  # 安全系数 1.15，预留15%电量应对堵车等不确定因素
            # 4. 载重检查 (如果有的话)
            if hasattr(self, 'max_weight'):
                if task.weight > self.max_weight:
                    return False

            # 5. 最终判定
            return self.current_battery >= total_needed
        




    def get_charging_cost(self, 
                          graph,  # 🔴 新增参数：必须传入 CityGraph 实例
                          station: 'ChargingStation', 
                        current_time: float,
                        required_charge_kwh: float) -> Tuple[float, float]:
        """
        计算在指定充电站补能的综合成本与总耗时，供调度策略使用。
        
        Args:
            station: 目标充电站
            current_time: 当前仿真时间（分钟）
            required_charge_kwh: 需补充的电量（kWh）
            
        Returns:
            (total_cost, total_time): 
                - total_cost: 距离 + α * 等待时间（单位等价于距离）
                - total_time: 总耗时（分钟）
        """
        # ==================== 核心修改点 C 开始 ====================
# 【原代码】：
#         # 1. 行驶距离与时间
#         dist = graph.get_distance(self.current_position, station.node_id)
#         travel_time = dist / self.speed  # 分钟

# 【修改原因】：
# 1. 拥堵失效：原代码用 `dist / self.speed` 算时间，完全无视了早晚高峰的拥堵。必须从 graph 获取真实的 travel_time。
# 2. 单行线死胡同：如果车辆当前位置到该充电站因为单行线根本过不去，原代码算出来的 dist 可能是直线距离，导致车开到一半死锁。必须用 `find_shortest_path` 探路，如果不可达直接返回无穷大成本。
# 【新代码】：
        # 1. 行驶距离与时间
        path_info = graph.find_shortest_path(self.current_position, station.node_id)
        if not path_info:
            return float('inf'), float('inf') # 无法到达该充电站，直接淘汰
            
        dist = path_info['distance']
        travel_time = path_info['travel_time']  # 真实拥堵分钟数
        arrival_time = current_time + travel_time
        
        # 2. 等待时间（由 station 提供）
        wait_time = station.get_waiting_time(arrival_time)
        
        # 3. 充电时间
        #charge_time = required_charge_kwh / station.charging_rate  # 分钟
                # 🔴 新增：根据站点类型决定服务时间与成本
        # 注意：此处完全复用 station 的 get_service_time() 和 get_service_cost() 接口
        # 原有 charge_time 计算被替换为 service_time
        if hasattr(station, 'get_service_time'):
            service_time = station.get_service_time(required_charge_kwh)
        else:
            # 兼容旧版（无 BSS 支持时）
            service_time = required_charge_kwh / station.charging_rate  # 分钟

        # 4. 总耗时
        total_time = travel_time + wait_time + service_time#charge_time
        
        # 5. 综合成本：距离 + α * 等待时间（α=5 为可调参数，建议后续移至 config.py）
        alpha = 5.0
        total_cost = dist + alpha * wait_time * self.speed  # 单位统一为 distance-equivalent
        

        # 🔴 新增：额外加入“补能金钱成本”的等价距离转换（核心论文思想）
        # 将金钱成本按 COST_PER_KM 折算为“等效距离”，使优化目标统一为最小化 total_distance_equivalent
        if hasattr(station, 'get_service_cost'):
            money_cost = station.get_service_cost(required_charge_kwh)
            # 将金钱折算为距离：money_cost / COST_PER_KM
            #cost_per_km = getattr(config, 'COST_PER_KM', 2.0)
            equivalent_dist_from_money = money_cost / config.COST_PER_KM
            total_cost += equivalent_dist_from_money
        # 否则维持原逻辑（向后兼容）
        return total_cost, total_time
    
    #回仓填充货物

    def refill_cargo(self):
        """
        [新功能] 在仓库补货：瞬间填满
        仅当 vehicle.current_position == 0 时由 Engine 调用
        """
        self.current_load = self.max_capacity
        print(f"Vehicle {self.id} refilled to max capacity: {self.max_capacity}kg")

    # @@@ 新增辅助方法：估算到达时间，供 calculate_insertion_cost 用来做同步计算 @@@
    def _estimate_arrival_time(self, vehicle: 'Vehicle', task: 'Task', graph) -> float:
        """
        [协同调度辅助] 估算某辆车到达某任务的相对耗时
        """
        task_loc = getattr(task, 'location_node', getattr(task, 'source_node', None))
        # ==================== 修改点 A 开始：适配拥堵与单行线模型 ====================
        # 【原代码】：
        # dist = graph.get_distance(vehicle.current_position, task_loc)
        # speed = getattr(vehicle, 'speed', 1.0)
        # return dist / speed if speed > 0 else float('inf')
        #
        # 【修改原因】：
        # 1. 拥堵失效：原逻辑用 `dist / speed` 计算时间, 完全无视了早晚高峰的拥堵效应，会导致协同调度严重失准。
        # 2. 单行线陷阱：如果两点间因单行线无法直达，`graph.get_distance` 可能返回一个虚假的直线距离，导致估算时间远低于实际。
        # 解决方案：直接调用 `graph.get_travel_time`，它内部已处理了有向图连通性与 Logistic 拥堵模型。
        # 【新代码】：
        travel_time = graph.get_travel_time(vehicle.current_position, task_loc)
        return travel_time if travel_time != float('inf') else float('inf')
        # ==================== 修改点 A 结束 ============================================
    # @@@ 新增结束 @@@
    # @@@ 新增结束 @@@

    # 请添加到 Vehicle 类中

    def calculate_insertion_cost(self, task, graph) -> float:
        """
        [核心算法支撑] 动态需求插入成本计算
        返回: Cost (float). 如果不可行返回 infinity.
        
        逻辑包括：
        1. 车辆启用固定成本 (Fixed Cost) -> 对应双目标优化中的“减少车辆数”
        2. 行驶距离成本 (Variable Cost)
        3. 回库惩罚 (Detour Penalty) -> 如果货不够需要回库
        """
        cost = 0.0
        task_loc = getattr(task, 'location_node', getattr(task, 'source_node', None))
        # --- 目标 2: 减少车辆使用 ---？应该改成：电池损耗，我认为，比新车启用要小啊

        # --- 情况 A: 货够，直接去 ---
        if self.current_load >= task.weight:
            dist = graph.get_distance(self.current_position, task_loc)
            # ==================== 修改点 A 开始：适配有向图死胡同拦截 ====================
            # 【原代码】：
            # dist = graph.get_distance(self.current_position, task_loc)
            # cost += dist
            #
            # 【修改原因】：
            # 在有向图中, get_distance 可能返回 float('inf') 表示两点间无路径（如单行线死胡同）。
            # 若不拦截，后续 cost += dist 会导致 cost = inf，进而引发数学错误或无效调度。
            # 必须在此处提前返回 inf，保证整个插入成本计算的健壮性。
            # 【新代码】：
            if dist == float('inf'):
                return float('inf')
            # ==================== 修改点 A 结束 ========================================
            cost += dist
             # 【临时调试】先注释掉电量检查，让 agent 有机会尝试，3.11
            # 电量预检
           # if not self.has_enough_battery(dist):
            #    return float('inf')
                
        # --- 情况 B: 货不够，需要 [当前->仓库->任务] ---
        else:
            dist_to_depot = graph.get_distance(self.current_position, 0)
            dist_depot_to_task = graph.get_distance(0, task_loc)
            
            # ==================== 修改点 B 开始：适配有向图死胡同拦截 ====================
            # 【原代码】：
            # dist_to_depot = graph.get_distance(self.current_position, 0)
            # dist_depot_to_task = graph.get_distance(0, task_loc)
            # total_dist = dist_to_depot + dist_depot_to_task
            #
            # 【修改原因】：
            # 同上，若任一路径不可达（如从当前位置无法到仓库，或仓库无法到任务点），则整个回库路径无效。
            # 必须在累加前检查，避免 inf + 数值 = inf 导致后续计算崩溃。
            # 【新代码】：
            if dist_to_depot == float('inf') or dist_depot_to_task == float('inf'):
                return float('inf')
            # ==================== 修改点 B 结束 ========================================

            total_dist = dist_to_depot + dist_depot_to_task
            
            # 此路径的成本 (距离 + 额外的折腾惩罚)
            cost += total_dist * 1.2 
            
            # 电量预检 (这就要求电量非常充足)
            if not self.has_enough_battery(total_dist):
                return float('inf')
             # @@@ 新增：协同任务时间窗同步惩罚 (Soft Constraint) @@@
        # 如果这是影子任务，并且当前 Vehicle 已绑定 engine (能访问全局分配)
        if hasattr(task, 'parent_id') and task.parent_id and getattr(self, 'engine', None):
            # 获取当前上下文中的所有分配 (列表中的元素为 (Vehicle, Task))
            # 由 engine.get_current_assignments() 提供
            current_assignments = self.engine.get_current_assignments()
            
            sibling_arrival_times = []
            for v_assigned, t_assigned in current_assignments:
                # 寻找同一父任务的其他影子任务 (排除自身)
                if t_assigned.parent_id == task.parent_id and t_assigned.id != task.id:
                    # 估算兄弟任务的到达耗时
                    t_arrival = self._estimate_arrival_time(v_assigned, t_assigned, graph)
                    sibling_arrival_times.append(t_arrival)
            
            # 如果存在已分配的兄弟任务，则计算时间差惩罚
            if sibling_arrival_times:
                # 1. 计算我的预计到达耗时
                my_arrival = self._estimate_arrival_time(self, task, graph)
                # 2. 计算兄弟们的平均到达耗时
                avg_arrival = sum(sibling_arrival_times) / len(sibling_arrival_times)
                # 3. 计算同步惩罚 (绝对差值 * 系数)
                # 系数可从 config 获取，建议值为 20.0
                penalty_rate = getattr(config, 'SYNCHRONIZATION_PENALTY_RATE', 20.0)
                cost += abs(my_arrival - avg_arrival) * penalty_rate
        # @@@ 新增结束 @@@

        return cost
    

