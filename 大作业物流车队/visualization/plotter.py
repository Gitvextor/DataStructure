"""
plotter.py - Visualization tools for simulation results
"""
from typing import List, Dict, Optional
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from models.graph import CityGraph
from models.vehicle import Vehicle
from models.task import Task, TaskStatus
from models.station import ChargingStation
import config

class SimulationPlotter:
    """Visualization tools for EV fleet scheduling simulation."""
    
    def __init__(self, figsize: tuple = (12, 8)):
        """Initialize plotter with default figure size."""
        self.figsize = figsize
        # Use a compatible style
        try:
            plt.style.use('seaborn-v0_8-whitegrid')
        except:
            plt.style.use('ggplot')
    
    def plot_city_map(self,
                      graph: CityGraph,
                      stations: Dict[int, ChargingStation],
                      tasks: List[Task] = None,
                      vehicles: List[Vehicle] = None,
                      title: str = "City Map",
                      save_path: str = None):
        """
        Plot city map with depot, stations, tasks, and vehicles.
        """
        fig, ax = plt.subplots(figsize=self.figsize)
        
        # Plot depot
        depot_pos = graph.get_node_position(0)
        ax.scatter(*depot_pos, c='red', s=200, marker='s', 
                   label='Depot', zorder=5, edgecolors='black')
        
        # Plot charging stations
        for station_node in stations.keys():
            pos = graph.get_node_position(station_node)
            ax.scatter(*pos, c='green', s=150, marker='^',
                       zorder=4, edgecolors='black')
        ax.scatter([], [], c='green', s=150, marker='^', label='Charging Station')
        
        # Plot tasks
        if tasks:
            pending = [t for t in tasks if t.status == TaskStatus.PENDING]
            completed = [t for t in tasks if t.status == TaskStatus.COMPLETED]
            failed = [t for t in tasks if t.status == TaskStatus.FAILED]
            
            if pending:
                ax.scatter([t.x for t in pending], [t.y for t in pending],
                          c='blue', s=80, marker='o', alpha=0.7, label='Pending Tasks')
            if completed:
                ax.scatter([t.x for t in completed], [t.y for t in completed],
                          c='lightgreen', s=80, marker='o', alpha=0.7, label='Completed')
            if failed:
                ax.scatter([t.x for t in failed], [t.y for t in failed],
                          c='red', s=80, marker='x', alpha=0.7, label='Failed')
        
        # Plot vehicles
        if vehicles:
            colors = plt.cm.tab10(np.linspace(0, 1, len(vehicles)))
            for i, vehicle in enumerate(vehicles):
                pos = graph.get_node_position(vehicle.current_position)
                ax.scatter(*pos, c=[colors[i]], s=120, marker='D',
                          edgecolors='black', linewidths=2, zorder=6)
                ax.annotate(f'V{vehicle.id}', pos, textcoords="offset points",
                           xytext=(5, 5), fontsize=8)
        
        ax.set_xlim(-2, graph.city_size + 2)
        ax.set_ylim(-2, graph.city_size + 2)
        ax.set_xlabel('X (km)')
        ax.set_ylabel('Y (km)')
        ax.set_title(title)
        ax.legend(loc='upper right')
        ax.set_aspect('equal')
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        
        return fig, ax
    
    def plot_simulation_history(self,
                                history: Dict,
                                title: str = "Simulation Progress",
                                save_path: str = None):
        """
        Plot simulation history over time.
        """
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        
        time = history['time']
        
        # Task status over time
        ax1 = axes[0, 0]
        ax1.plot(time, history['pending_tasks'], 'b-', label='Pending', linewidth=2)
        ax1.plot(time, history['completed_tasks'], 'g-', label='Completed', linewidth=2)
        ax1.plot(time, history['failed_tasks'], 'r-', label='Failed', linewidth=2)
        ax1.set_xlabel('Time (minutes)')
        ax1.set_ylabel('Number of Tasks')
        ax1.set_title('Task Status Over Time')
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        
        # Average battery level
        ax2 = axes[0, 1]
        ax2.plot(time, history['avg_battery'], 'orange', linewidth=2)
        ax2.fill_between(time, 0, history['avg_battery'], alpha=0.3, color='orange')
        ax2.set_xlabel('Time (minutes)')
        ax2.set_ylabel('Average Battery (kWh)')
        ax2.set_title('Fleet Average Battery Level')
        ax2.grid(True, alpha=0.3)
        
        # Vehicles charging over time
        ax3 = axes[1, 0]
        ax3.bar(time, history['vehicles_charging'], width=config.TIME_STEP*0.8, 
                color='purple', alpha=0.7)
        ax3.set_xlabel('Time (minutes)')
        ax3.set_ylabel('Vehicles Charging')
        ax3.set_title('Number of Vehicles Charging')
        ax3.grid(True, alpha=0.3)
        
        # Cumulative completed vs failed
        ax4 = axes[1, 1]
        completed = history['completed_tasks']
        failed = history['failed_tasks']
        ax4.fill_between(time, 0, completed, alpha=0.5, color='green', label='Completed')
        ax4.fill_between(time, completed, [c+f for c, f in zip(completed, failed)], 
                        alpha=0.5, color='red', label='Failed')
        ax4.set_xlabel('Time (minutes)')
        ax4.set_ylabel('Cumulative Tasks')
        ax4.set_title('Cumulative Task Completion')
        ax4.legend()
        ax4.grid(True, alpha=0.3)
        
        plt.suptitle(title, fontsize=14, fontweight='bold')
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        
        return fig, axes
    
    def plot_strategy_comparison(self,
                                 results: List[Dict],
                                 metrics: List[str] = None,
                                 title: str = "Strategy Comparison",
                                 save_path: str = None):
        """
        Plot comparison of different strategies.
        
        Args:
            results: List of result dictionaries from different strategies
            metrics: Metrics to compare
            title: Plot title
            save_path: Path to save figure
        """
        if metrics is None:
            metrics = ['total_cost', 'completion_rate', 'avg_delay', 'total_distance']
        
        strategies = [r.get('strategy', f'Strategy {i}') for i, r in enumerate(results)]
        n_metrics = len(metrics)
        
        fig, axes = plt.subplots(1, n_metrics, figsize=(4*n_metrics, 5))
        if n_metrics == 1:
            axes = [axes]
        
        colors = plt.cm.Set2(np.linspace(0, 1, len(strategies)))
        
        for idx, metric in enumerate(metrics):
            ax = axes[idx]
            values = [r.get(metric, 0) for r in results]
            
            bars = ax.bar(strategies, values, color=colors, edgecolor='black')
            ax.set_ylabel(metric.replace('_', ' ').title())
            ax.set_title(metric.replace('_', ' ').title())
            
            # Add value labels on bars
            for bar, val in zip(bars, values):
                height = bar.get_height()
                ax.annotate(f'{val:.1f}',
                           xy=(bar.get_x() + bar.get_width() / 2, height),
                           xytext=(0, 3),
                           textcoords="offset points",
                           ha='center', va='bottom', fontsize=9)
            
            ax.tick_params(axis='x', rotation=45)
        
        plt.suptitle(title, fontsize=14, fontweight='bold')
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        
        return fig, axes
    
    def plot_scale_comparison(self,
                              experiment_results: Dict,
                              metric: str = 'total_cost',
                              title: str = "Performance Across Scales",
                              save_path: str = None):
        """
        Plot comparison across different problem scales.
        
        Args:
            experiment_results: Results from run_comparison_experiments
            metric: Metric to compare
            title: Plot title
            save_path: Path to save figure
        """
        fig, ax = plt.subplots(figsize=self.figsize)
        
        scales = list(experiment_results['by_scale'].keys())
        strategies = list(experiment_results['by_scale'][scales[0]].keys())
        
        x = np.arange(len(scales))
        width = 0.25
        
        colors = plt.cm.Set1(np.linspace(0, 1, len(strategies)))
        
        for i, strategy in enumerate(strategies):
            values = [experiment_results['by_scale'][scale][strategy].get(metric, 0) 
                     for scale in scales]
            offset = (i - len(strategies)/2 + 0.5) * width
            bars = ax.bar(x + offset, values, width, label=strategy, 
                         color=colors[i], edgecolor='black')
        
        ax.set_xlabel('Problem Scale')
        ax.set_ylabel(metric.replace('_', ' ').title())
        ax.set_title(title)
        ax.set_xticks(x)
        ax.set_xticklabels([s.upper() for s in scales])
        ax.legend()
        ax.grid(True, alpha=0.3, axis='y')
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        
        return fig, ax
    
    def plot_vehicle_routes(self,
                            graph: CityGraph,
                            vehicles: List[Vehicle],
                            tasks: List[Task],
                            stations: Dict[int, ChargingStation],
                            title: str = "Vehicle Routes",
                            save_path: str = None):
        """
        Plot vehicle routes on city map.
        """
        fig, ax = self.plot_city_map(graph, stations, tasks, vehicles, title)
        
        # Draw routes for each vehicle
        colors = plt.cm.tab10(np.linspace(0, 1, len(vehicles)))
        
        for i, vehicle in enumerate(vehicles):
            if hasattr(vehicle, 'route_history') and vehicle.route_history:
                route_positions = [graph.get_node_position(node) 
                                  for node in vehicle.route_history]
                if len(route_positions) > 1:
                    xs, ys = zip(*route_positions)
                    ax.plot(xs, ys, '-', color=colors[i], linewidth=2, 
                           alpha=0.7, label=f'Vehicle {vehicle.id} Route')
        
        ax.legend(loc='upper right')
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        
        return fig, ax
    
    def plot_cost_breakdown(self,
                            results: Dict,
                            title: str = "Cost Breakdown",
                            save_path: str = None):
        """
        Plot pie chart of cost breakdown.
        """
        fig, ax = plt.subplots(figsize=(10, 8))
        
        cost_components = {
            'Distance Cost': results.get('distance_cost', 0),
            'Charging Cost': results.get('charging_cost', 0),
            'Delay Penalty': results.get('delay_penalty', 0),
            'Failure Penalty': results.get('failure_penalty', 0)
        }
        
        # Filter out zero values
        cost_components = {k: v for k, v in cost_components.items() if v > 0}
        
        if cost_components:
            labels = list(cost_components.keys())
            sizes = list(cost_components.values())
            colors = ['#66b3ff', '#99ff99', '#ffcc99', '#ff9999']
            explode = [0.05] * len(labels)
            
            wedges, texts, autotexts = ax.pie(sizes, explode=explode, labels=labels,
                                               colors=colors[:len(labels)],
                                               autopct='%1.1f%%', shadow=True,
                                               startangle=90)
            
            ax.set_title(f"{title}\nTotal Cost: {results.get('total_cost', 0):.2f}")
        else:
            ax.text(0.5, 0.5, 'No cost data available', ha='center', va='center')
            ax.set_title(title)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        
        return fig, ax
    
    def plot_gap_analysis(self,
                          dynamic_results: List[Dict],
                          optimal_cost: float,
                          title: str = "Gap Analysis: Dynamic vs Optimal",
                          save_path: str = None):
        """
        Plot gap analysis comparing dynamic strategies with optimal solution.
        """
        fig, ax = plt.subplots(figsize=self.figsize)
        
        strategies = [r.get('strategy', f'S{i}') for i, r in enumerate(dynamic_results)]
        costs = [r.get('total_cost', 0) for r in dynamic_results]
        gaps = [(c - optimal_cost) / optimal_cost * 100 if optimal_cost > 0 else 0 
                for c in costs]
        
        x = np.arange(len(strategies) + 1)
        all_strategies = strategies + ['Optimal']
        all_costs = costs + [optimal_cost]
        
        colors = ['#ff9999'] * len(strategies) + ['#99ff99']
        
        bars = ax.bar(x, all_costs, color=colors, edgecolor='black')
        
        # Add gap labels
        for i, (bar, gap) in enumerate(zip(bars[:-1], gaps)):
            height = bar.get_height()
            ax.annotate(f'Gap: {gap:.1f}%',
                       xy=(bar.get_x() + bar.get_width() / 2, height),
                       xytext=(0, 3),
                       textcoords="offset points",
                       ha='center', va='bottom', fontsize=9, color='red')
        
        ax.set_xlabel('Strategy')
        ax.set_ylabel('Total Cost')
        ax.set_title(title)
        ax.set_xticks(x)
        ax.set_xticklabels(all_strategies, rotation=45)
        ax.axhline(y=optimal_cost, color='green', linestyle='--', 
                   label=f'Optimal: {optimal_cost:.2f}')
        ax.legend()
        ax.grid(True, alpha=0.3, axis='y')
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        
        return fig, ax
    
    def show_all(self):
        """Display all created figures."""
        plt.show()
    
    def close_all(self):
        """Close all figures."""
        plt.close('all')