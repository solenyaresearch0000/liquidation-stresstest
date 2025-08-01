import pandas as pd
import numpy as np
import json
from datetime import datetime, timedelta
from typing import Dict, List, Tuple
import warnings
from scipy import stats
import os
from multiprocessing import Pool, cpu_count
import time

warnings.filterwarnings('ignore')

class CDPStressTestFramework:
    def __init__(self, tvl: float = 100_000_000, data_directory: str = './', 
                 time_resolution: int = 5):
        """
        Initialize the stress test framework
        time_resolution: minutes between price updates (5 = 5-minute candles instead of 1-minute)
        """
        self.tvl = tvl
        self.liquidator_capital = tvl * 0.10  # 10% of TVL
        self.liquidation_threshold = 135  # %
        self.soft_liquidation_threshold = 165  # %
        self.oracle_delay = 5  # minutes
        self.data_directory = data_directory
        self.time_resolution = time_resolution  # Reduce granularity for speed
        
        # Define assets based on your files
        self.collateral_assets = ['bitcoin', 'eth', 'usdc']
        self.synthetic_assets = ['sol', 'ada', 'bnb', 'xrp', 'doge']
        
        # Mapping from filename to asset name
        self.file_mapping = {
            'bitcoin_ohlc.json': 'bitcoin',
            'eth_ohlc.json': 'eth',
            'usdc_ohlc.json': 'usdc',
            'sol_ohlc.json': 'sol',
            'ada_ohlc.json': 'ada',
            'bnb_ohlc.json': 'bnb',
            'xrp_ohlc.json': 'xrp',
            'doge_ohlc.json': 'doge'
        }
        
        # Storage for loaded data
        self.price_data = {}
        
    def load_json_ohlc(self, filename: str) -> pd.DataFrame:
        """Load OHLC data from JSON file"""
        filepath = os.path.join(self.data_directory, filename)
        asset_name = self.file_mapping.get(filename, filename.replace('_ohlc.json', ''))
        
        print(f"Loading {filename}...")
        
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            # Convert to DataFrame
            df = pd.DataFrame(data, columns=['timestamp', 'open', 'high', 'low', 'close'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df['asset'] = asset_name
            
            # Calculate daily metrics
            df['daily_return'] = df['close'].pct_change()
            df['volatility'] = (df['high'] - df['low']) / df['open']
            df['max_drawdown'] = (df['low'] - df['open']) / df['open']
            
            # Store the initial price for normalization
            df['price_normalized'] = df['close'] / df['close'].iloc[0]
            
            return df
            
        except Exception as e:
            print(f"Error loading {filename}: {e}")
            return pd.DataFrame()
    
    def load_all_price_data(self) -> Dict[str, pd.DataFrame]:
        """Load all JSON files"""
        for filename, asset_name in self.file_mapping.items():
            df = self.load_json_ohlc(filename)
            if not df.empty:
                self.price_data[asset_name] = df
        
        return self.price_data
    
    def generate_cdp_positions_vectorized(self, num_positions: int = 1000) -> pd.DataFrame:
        """Generate CDP positions using vectorized operations"""
        # Pre-allocate arrays
        position_ids = np.arange(num_positions)
        
        # Define distribution parameters
        categories = ['Conservative', 'Moderate', 'Aggressive', 'Risky']
        weights = [0.30, 0.50, 0.15, 0.05]
        ratio_ranges = [(250, 220), (220, 180), (180, 165), (165, 135)]
        size_params = [(50000, 100000), (25000, 75000), (15000, 50000), (10000, 30000)]
        
        # Generate positions per category
        positions_list = []
        position_id = 0
        
        for cat, weight, (max_ratio, min_ratio), (avg_size, max_size) in zip(
            categories, weights, ratio_ranges, size_params):
            
            count = int(num_positions * weight)
            
            # Vectorized generation
            collateral_ratios = np.random.uniform(min_ratio, max_ratio, count)
            position_sizes = np.random.lognormal(np.log(avg_size), 0.5, count)
            position_sizes = np.minimum(position_sizes, min(max_size, self.tvl * 0.01))
            debt_amounts = position_sizes / (collateral_ratios / 100)
            
            # Random asset selection
            collateral_types = np.random.choice(self.collateral_assets, count, p=[0.5, 0.4, 0.1])
            synthetic_assets = np.random.choice(self.synthetic_assets, count)
            
            # Create DataFrame for this category
            cat_positions = pd.DataFrame({
                'position_id': np.arange(position_id, position_id + count),
                'collateral_type': collateral_types,
                'collateral_amount': position_sizes,
                'synthetic_asset': synthetic_assets,
                'debt_amount': debt_amounts,
                'initial_collateral_ratio': collateral_ratios,
                'current_collateral_ratio': collateral_ratios,
                'created_at': 0,
                'liquidated': False,
                'liquidated_at': None,
                'risk_category': cat
            })
            
            positions_list.append(cat_positions)
            position_id += count
        
        return pd.concat(positions_list, ignore_index=True)
    
    def simulate_intraday_prices_fast(self, daily_data: pd.DataFrame, 
                                    stress_multiplier: float = 1.0) -> pd.DataFrame:
        """Faster intraday price generation using vectorized operations"""
        minutes_per_day = 1440 // self.time_resolution
        all_intraday = []
        
        for _, day in daily_data.iterrows():
            # Use vectorized approach
            daily_vol = (day['high'] - day['low']) / day['open']
            minute_vol = daily_vol / np.sqrt(minutes_per_day) * stress_multiplier
            
            # Generate all random shocks at once
            shocks = np.random.normal(0, minute_vol * day['open'], minutes_per_day)
            
            # Linear interpolation from open to close
            base_prices = np.linspace(day['open'], day['close'], minutes_per_day)
            
            # Add shocks
            prices = base_prices + shocks
            
            # Ensure we respect high/low bounds
            prices = np.clip(prices, day['low'] * 0.999, day['high'] * 1.001)
            prices[0] = day['open']
            prices[-1] = day['close']
            
            # Create timestamps
            base_time = day['timestamp'].replace(hour=0, minute=0, second=0)
            timestamps = [base_time + timedelta(minutes=i*self.time_resolution) 
                         for i in range(minutes_per_day)]
            
            # Create DataFrame
            intraday_df = pd.DataFrame({
                'timestamp': timestamps,
                'price': prices,
                'asset': day['asset'],
                'normalized_price': prices / day['open']
            })
            
            all_intraday.append(intraday_df)
        
        return pd.concat(all_intraday, ignore_index=True) if all_intraday else pd.DataFrame()
    
    def identify_stress_periods(self, top_n: int = 10) -> List[Tuple]:
        """Identify most stressful historical periods - optimized"""
        stress_data = []
        
        # Vectorized computation for each asset
        for asset, df in self.price_data.items():
            # Group by date and calculate stress metrics
            df['date'] = df['timestamp'].dt.date
            daily_stats = df.groupby('date').agg({
                'max_drawdown': lambda x: abs(x.iloc[0]) if len(x) > 0 else 0,
                'volatility': 'first',
                'daily_return': lambda x: abs(x.iloc[0]) if len(x) > 0 and not pd.isna(x.iloc[0]) else 0
            }).reset_index()
            
            daily_stats['stress_score'] = (
                daily_stats['max_drawdown'] + 
                daily_stats['volatility'] + 
                daily_stats['daily_return']
            )
            daily_stats['asset'] = asset
            stress_data.append(daily_stats)
        
        # Combine all assets
        all_stress = pd.concat(stress_data, ignore_index=True)
        
        # Calculate average stress per date
        avg_stress = all_stress.groupby('date')['stress_score'].mean().reset_index()
        avg_stress = avg_stress.sort_values('stress_score', ascending=False)
        
        # Return top N dates
        return [(row['date'], row['stress_score']) for _, row in avg_stress.head(top_n).iterrows()]
    
    def run_cascade_simulation_optimized(self, scenario_data: pd.DataFrame, 
                                       positions: pd.DataFrame, 
                                       scenario_name: str = "Base", 
                                       verbose: bool = True) -> Dict:
        """Optimized cascade simulation using vectorized operations"""
        start_time = time.time()
        
        # Initialize metrics storage
        metrics = {
            'timestamps': [],
            'liquidations_per_period': [],
            'cumulative_liquidations': [],
            'pending_queue_size': [],
            'liquidator_capital_used': [],
            'liquidator_capital_available': [],
            'avg_collateral_ratio': [],
            'liquidations_by_category': {'Conservative': 0, 'Moderate': 0, 'Aggressive': 0, 'Risky': 0}
        }
        
        # Prepare data structures
        active_positions = positions.copy()
        active_positions['pending'] = False
        total_liquidations = 0
        liquidator_capital_used = 0
        
        # Get unique timestamps
        timestamps = sorted(scenario_data['timestamp'].unique())
        
        # Create price pivot table for faster lookup
        price_pivot = scenario_data.pivot(index='timestamp', columns='asset', values='normalized_price')
        price_pivot = price_pivot.fillna(1.0)  # Fill missing values with 1.0
        
        # Progress tracking
        total_steps = len(timestamps)
        update_interval = max(1, total_steps // 20)
        
        for step, timestamp in enumerate(timestamps):
            # Progress update
            if verbose and step % update_interval == 0:
                progress = (step / total_steps) * 100
                elapsed = time.time() - start_time
                eta = (elapsed / (step + 1)) * (total_steps - step - 1)
                print(f"  Progress: {progress:.1f}% | Elapsed: {elapsed:.1f}s | ETA: {eta:.1f}s", end='\r')
            
            # Get current prices
            current_prices = price_pivot.loc[timestamp]
            
            # Vectorized collateral ratio calculation
            collateral_prices = active_positions['collateral_type'].map(current_prices)
            synthetic_prices = active_positions['synthetic_asset'].map(current_prices)
            
            collateral_values = active_positions['collateral_amount'] * collateral_prices
            debt_values = active_positions['debt_amount'] * synthetic_prices
            
            # Update collateral ratios
            active_positions['current_collateral_ratio'] = np.where(
                debt_values > 0,
                (collateral_values / debt_values) * 100,
                np.inf
            )
            
            # Oracle update check
            if timestamp.minute % self.oracle_delay == 0:
                # Find newly liquidatable positions
                newly_liquidatable = (
                    (active_positions['current_collateral_ratio'] < self.liquidation_threshold) & 
                    (~active_positions['pending']) &
                    (~active_positions['liquidated'])
                )
                
                # Mark as pending
                active_positions.loc[newly_liquidatable, 'pending'] = True
                
                # Get all pending positions sorted by collateral ratio
                pending_positions = active_positions[
                    active_positions['pending'] & ~active_positions['liquidated']
                ].sort_values('current_collateral_ratio')
                
                # Process liquidations
                liquidations_this_period = 0
                
                if len(pending_positions) > 0:
                    # Calculate cumulative capital needed
                    pending_positions['cumsum_capital'] = pending_positions['collateral_amount'].cumsum()
                    
                    # Find how many we can liquidate
                    can_liquidate = pending_positions['cumsum_capital'] <= (
                        self.liquidator_capital - liquidator_capital_used
                    )
                    
                    # Execute liquidations
                    positions_to_liquidate = pending_positions[can_liquidate]
                    liquidations_this_period = len(positions_to_liquidate)
                    
                    if liquidations_this_period > 0:
                        # Update metrics
                        total_liquidations += liquidations_this_period
                        liquidator_capital_used += positions_to_liquidate['collateral_amount'].sum()
                        
                        # Count by category
                        category_counts = positions_to_liquidate['risk_category'].value_counts()
                        for cat, count in category_counts.items():
                            metrics['liquidations_by_category'][cat] += count
                        
                        # Mark as liquidated
                        active_positions.loc[positions_to_liquidate.index, 'liquidated'] = True
                        active_positions.loc[positions_to_liquidate.index, 'pending'] = False
            
            # Record metrics
            metrics['timestamps'].append(timestamp)
            metrics['liquidations_per_period'].append(liquidations_this_period)
            metrics['cumulative_liquidations'].append(total_liquidations)
            metrics['pending_queue_size'].append(
                len(active_positions[active_positions['pending'] & ~active_positions['liquidated']])
            )
            metrics['liquidator_capital_used'].append(liquidator_capital_used)
            metrics['liquidator_capital_available'].append(
                self.liquidator_capital - liquidator_capital_used
            )
            
            # Calculate average CR for non-liquidated positions
            non_liquidated = active_positions[~active_positions['liquidated']]
            avg_cr = non_liquidated['current_collateral_ratio'].mean() if len(non_liquidated) > 0 else 0
            metrics['avg_collateral_ratio'].append(avg_cr)
        
        if verbose:
            print()  # New line after progress
        
        # Summary statistics
        summary = {
            'scenario': scenario_name,
            'total_liquidations': total_liquidations,
            'liquidation_rate': total_liquidations / len(positions) * 100,
            'max_queue_depth': max(metrics['pending_queue_size']),
            'capital_exhausted': liquidator_capital_used >= self.liquidator_capital * 0.95,
            'avg_final_cr': metrics['avg_collateral_ratio'][-1] if metrics['avg_collateral_ratio'] else 0,
            'system_survived': metrics['avg_collateral_ratio'][-1] > 100 if metrics['avg_collateral_ratio'] else False,
            'cascade_duration': len([x for x in metrics['liquidations_per_period'] if x > 0]),
            'liquidations_by_category': metrics['liquidations_by_category'],
            'peak_capital_usage': max(metrics['liquidator_capital_used']) / self.liquidator_capital * 100,
            'detailed_metrics': metrics,
            'simulation_time': time.time() - start_time
        }
        
        if verbose:
            self.print_simulation_summary(summary)
            
        return summary
    
    def phase1_historical_stress_test(self, positions: pd.DataFrame) -> Dict:
        """Run stress tests using historical data - optimized version"""
        print("\n=== PHASE 1: Historical Stress Test ===")
        
        # Find stress periods
        print("Identifying stress periods...")
        volatile_days = self.identify_stress_periods(top_n=10)
        
        results = {}
        # Test top worst days
        for i, (date, severity) in enumerate(volatile_days):
            print(f"\n[{i+1}/10] Testing historical scenario: {date} (severity: {severity:.3f})")
            
            # Extract day's data
            scenario_data = []
            for asset, df in self.price_data.items():
                day_data = df[df['timestamp'].dt.date == date]
                if not day_data.empty:
                    # Use fast intraday generation
                    intraday = self.simulate_intraday_prices_fast(day_data)
                    scenario_data.append(intraday)
            
            if scenario_data:
                combined_data = pd.concat(scenario_data, ignore_index=True)
                
                # Run optimized simulation
                result = self.run_cascade_simulation_optimized(
                    combined_data,
                    positions.copy(),
                    scenario_name=f"Historical_{date}",
                    verbose=True
                )
                
                results[str(date)] = result
                print(f"  Simulation completed in {result['simulation_time']:.1f}s")
                
        return results
    
    def phase2_synthetic_scenarios(self, positions: pd.DataFrame) -> Dict:
        """Create and test synthetic extreme scenarios - optimized"""
        print("\n=== PHASE 2: Synthetic Extreme Scenarios ===")
        
        results = {}
        
        scenarios = {
            'flash_crash': {
                'collateral_drops': {'bitcoin': 0.60, 'eth': 0.55, 'usdc': 0.98},
                'synthetic_changes': {'sol': 1.30, 'ada': 1.25, 'bnb': 1.20, 'xrp': 1.35, 'doge': 1.50}
            },
            'death_spiral': {
                'collateral_drops': {'bitcoin': 0.40, 'eth': 0.35, 'usdc': 0.95},
                'synthetic_changes': {'sol': 1.60, 'ada': 1.50, 'bnb': 1.45, 'xrp': 1.70, 'doge': 2.00}
            },
            'correlation_breakdown': {
                'collateral_drops': {'bitcoin': 0.70, 'eth': 0.50, 'usdc': 1.00},
                'synthetic_changes': {'sol': 0.80, 'ada': 1.40, 'bnb': 0.90, 'xrp': 1.30, 'doge': 0.60}
            }
        }
        
        for scenario_name, params in scenarios.items():
            print(f"\nTesting synthetic scenario: {scenario_name}")
            
            # Generate synthetic price data using vectorized operations
            minutes_per_day = 1440 // self.time_resolution
            base_time = pd.Timestamp('2024-01-01')
            timestamps = [base_time + timedelta(minutes=i*self.time_resolution) 
                         for i in range(minutes_per_day)]
            
            # Create price data for all assets at once
            scenario_data = []
            
            for asset in self.collateral_assets + self.synthetic_assets:
                # Get target multiplier
                if asset in params['collateral_drops']:
                    target_mult = params['collateral_drops'][asset]
                else:
                    target_mult = params['synthetic_changes'].get(asset, 1.0)
                
                # Vectorized price generation
                progress = np.minimum(np.arange(minutes_per_day) / (minutes_per_day * 0.25), 1.0)
                prices = 1.0 + (target_mult - 1.0) * progress
                
                # Add noise
                noise = np.random.normal(0, 0.005, minutes_per_day)
                prices += noise
                
                # Create DataFrame
                asset_df = pd.DataFrame({
                    'timestamp': timestamps,
                    'asset': asset,
                    'normalized_price': prices
                })
                scenario_data.append(asset_df)
            
            combined_data = pd.concat(scenario_data, ignore_index=True)
            
            # Run simulation
            result = self.run_cascade_simulation_optimized(
                combined_data,
                positions.copy(),
                scenario_name=f"Synthetic_{scenario_name}",
                verbose=True
            )
            
            results[scenario_name] = result
            print(f"  Simulation completed in {result['simulation_time']:.1f}s")
            
        return results
    
    def phase3_monte_carlo_parallel(self, positions: pd.DataFrame, num_simulations: int = 100) -> Dict:
        """Run Monte Carlo simulations in parallel"""
        print("\n=== PHASE 3: Monte Carlo Simulation ===")
        
        # Calculate parameters from historical data
        asset_params = {}
        for asset, df in self.price_data.items():
            returns = df['daily_return'].dropna()
            asset_params[asset] = {
                'mean_return': returns.mean(),
                'std_return': returns.std(),
                'asset': asset
            }
        
        # Prepare arguments for parallel processing
        sim_args = [
            (sim, asset_params, positions, self.time_resolution, self.liquidator_capital, 
             self.liquidation_threshold, self.oracle_delay, self.collateral_assets, 
             self.synthetic_assets)
            for sim in range(num_simulations)
        ]
        
        # Run simulations in parallel
        print(f"Running {num_simulations} simulations on {cpu_count()} CPU cores...")
        
        with Pool(processes=min(cpu_count(), 8)) as pool:
            results_list = pool.map(run_single_monte_carlo, sim_args)
        
        # Aggregate results
        results = {
            'total_liquidations': [r['total_liquidations'] for r in results_list],
            'max_queue_depth': [r['max_queue_depth'] for r in results_list],
            'capital_exhaustion': [r['capital_exhausted'] for r in results_list],
            'system_survived': [r['system_survived'] for r in results_list],
            'cascade_duration': [r['cascade_duration'] for r in results_list],
            'liquidation_rate': [r['liquidation_rate'] for r in results_list]
        }
        
        return results
    
    def print_simulation_summary(self, summary: Dict):
        """Print formatted simulation results"""
        print(f"\n{'='*60}")
        print(f"Scenario: {summary['scenario']}")
        print(f"{'='*60}")
        print(f"Total Liquidations: {summary['total_liquidations']} ({summary['liquidation_rate']:.1f}%)")
        print(f"Liquidations by Category:")
        for category, count in summary['liquidations_by_category'].items():
            print(f"  - {category}: {count}")
        print(f"Max Pending Queue: {summary['max_queue_depth']} positions")
        print(f"Peak Capital Usage: {summary['peak_capital_usage']:.1f}%")
        print(f"Capital Exhausted: {'YES' if summary['capital_exhausted'] else 'NO'}")
        print(f"System Survived: {'YES' if summary['system_survived'] else 'NO'}")
        print(f"Cascade Duration: {summary['cascade_duration']} oracle updates")
        print(f"Final Avg CR: {summary['avg_final_cr']:.1f}%")
    
    def generate_report(self, phase1_results: Dict, phase2_results: Dict, 
                       phase3_results: Dict) -> str:
        """Generate comprehensive stress test report"""
        report = f"""
CDP PROTOCOL STRESS TEST REPORT
==============================
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

SYSTEM PARAMETERS
-----------------
Total Value Locked (TVL): ${self.tvl:,.0f}
Liquidator Capital: ${self.liquidator_capital:,.0f} ({self.liquidator_capital/self.tvl*100:.1f}% of TVL)
Liquidation Threshold: {self.liquidation_threshold}%
Soft Liquidation Threshold: {self.soft_liquidation_threshold}%
Oracle Update Delay: {self.oracle_delay} minutes
Time Resolution: {self.time_resolution} minutes

PERFORMANCE METRICS
------------------
Total Simulation Time: {sum(r.get('simulation_time', 0) for r in phase1_results.values()):.1f}s
Average Time per Scenario: {np.mean([r.get('simulation_time', 0) for r in phase1_results.values()]):.1f}s

PHASE 1: HISTORICAL STRESS TEST RESULTS
---------------------------------------
"""
        # Phase 1 analysis
        if phase1_results:
            worst_historical = max(phase1_results.items(), key=lambda x: x[1]['liquidation_rate'])
            report += f"\nWorst Historical Day: {worst_historical[0]}"
            report += f"\n  - Liquidation Rate: {worst_historical[1]['liquidation_rate']:.1f}%"
            report += f"\n  - Peak Capital Usage: {worst_historical[1]['peak_capital_usage']:.1f}%"
            report += f"\n  - System Survived: {'Yes' if worst_historical[1]['system_survived'] else 'No'}"
            
            report += f"\n\nAll Historical Scenarios:"
            for date, result in sorted(phase1_results.items(), 
                                     key=lambda x: x[1]['liquidation_rate'], reverse=True):
                report += f"\n{date}: {result['total_liquidations']} liquidations ({result['liquidation_rate']:.1f}%)"
                if result['capital_exhausted']:
                    report += " [CAPITAL EXHAUSTED]"
                if not result['system_survived']:
                    report += " [SYSTEM FAILURE]"
        
        report += f"""

PHASE 2: SYNTHETIC EXTREME SCENARIOS
-----------------------------------
"""
        for scenario, result in phase2_results.items():
            report += f"\n{scenario}:"
            report += f"\n  - Total Liquidations: {result['total_liquidations']} ({result['liquidation_rate']:.1f}%)"
            report += f"\n  - Max Queue Depth: {result['max_queue_depth']} positions"
            report += f"\n  - Peak Capital Usage: {result['peak_capital_usage']:.1f}%"
            report += f"\n  - Capital Exhausted: {'Yes' if result['capital_exhausted'] else 'No'}"
            report += f"\n  - System Survived: {'Yes' if result['system_survived'] else 'No'}"
            report += f"\n  - Liquidations by Category:"
            for cat, count in result['liquidations_by_category'].items():
                report += f"\n    - {cat}: {count}"
        
        # Phase 3 analysis
        if phase3_results:
            report += f"""

PHASE 3: MONTE CARLO ANALYSIS ({len(phase3_results['total_liquidations'])} simulations)
---------------------------------------------
"""
            # Calculate statistics
            liq_percentiles = np.percentile(phase3_results['liquidation_rate'], [50, 90, 95, 99])
            survival_rate = sum(phase3_results['system_survived']) / len(phase3_results['system_survived']) * 100
            capital_exhaustion_rate = sum(phase3_results['capital_exhaustion']) / len(phase3_results['capital_exhaustion']) * 100
            
            report += f"\nLiquidation Rate Distribution:"
            report += f"\n  - Mean: {np.mean(phase3_results['liquidation_rate']):.1f}%"
            report += f"\n  - Std Dev: {np.std(phase3_results['liquidation_rate']):.1f}%"
            report += f"\n  - 50th percentile: {liq_percentiles[0]:.1f}%"
            report += f"\n  - 90th percentile: {liq_percentiles[1]:.1f}%"
            report += f"\n  - 95th percentile: {liq_percentiles[2]:.1f}%"
            report += f"\n  - 99th percentile: {liq_percentiles[3]:.1f}%"
            
            report += f"\n\nSystem Metrics:"
            report += f"\n  - Survival Rate: {survival_rate:.1f}%"
            report += f"\n  - Capital Exhaustion Rate: {capital_exhaustion_rate:.1f}%"
            report += f"\n  - Avg Cascade Duration: {np.mean(phase3_results['cascade_duration']):.1f} periods"
        
        # Risk assessment
        report += f"""

RISK ASSESSMENT
---------------
"""
        # Determine risk level based on Monte Carlo results
        if phase3_results:
            if survival_rate < 90:
                risk_level = "CRITICAL"
            elif survival_rate < 95:
                risk_level = "HIGH"
            elif survival_rate < 99:
                risk_level = "MODERATE"
            else:
                risk_level = "LOW"
        else:
            risk_level = "UNKNOWN"
        
        report += f"\nOverall Risk Level: {risk_level}"
        
        # Recommendations
        report += f"""

RECOMMENDATIONS
---------------
"""
        
        if risk_level in ["CRITICAL", "HIGH"]:
            report += f"\n1. URGENT: System shows high failure risk"
            report += f"\n   - Consider increasing liquidation threshold to 140-150%"
            report += f"\n   - Increase liquidator capital to 15-20% of TVL"
            report += f"\n   - Implement emergency circuit breakers"
        
        if phase3_results and capital_exhaustion_rate > 10:
            report += f"\n2. Capital Constraints: {capital_exhaustion_rate:.1f}% of scenarios exhaust liquidator capital"
            report += f"\n   - Implement dynamic liquidator incentives"
            report += f"\n   - Consider liquidation auctions for large positions"
            report += f"\n   - Add liquidator capital monitoring and alerts"
        
        if phase2_results and max([r['max_queue_depth'] for r in phase2_results.values()]) > 50:
            report += f"\n3. Queue Management: Large pending liquidation queues observed"
            report += f"\n   - Implement priority queue based on collateral ratio"
            report += f"\n   - Consider partial liquidations to reduce queue size"
            report += f"\n   - Add queue depth circuit breaker"
        
        if phase2_results:
            worst_synthetic = max(phase2_results.items(), key=lambda x: x[1]['liquidation_rate'])
            if worst_synthetic[1]['liquidation_rate'] > 30:
                report += f"\n4. Extreme Scenario Vulnerability: {worst_synthetic[0]} causes {worst_synthetic[1]['liquidation_rate']:.1f}% liquidations"
                report += f"\n   - Implement position size limits (max 0.5% of TVL)"
                report += f"\n   - Add synthetic asset minting caps"
                report += f"\n   - Consider dynamic fees based on system stress"
        
        report += f"""

SUGGESTED PARAMETER CHANGES
---------------------------
Based on the stress test results, consider:

1. Liquidation Threshold: {self.liquidation_threshold}% → {min(150, self.liquidation_threshold + 10)}%
2. Liquidator Capital: {self.liquidator_capital/self.tvl*100:.1f}% → {min(20, self.liquidator_capital/self.tvl*100 + 5):.1f}% of TVL
3. Position Size Limit: None → {self.tvl * 0.005:,.0f} (0.5% of TVL)
4. Oracle Update Frequency: {self.oracle_delay} min → {max(1, self.oracle_delay - 2)} min during high volatility

CIRCUIT BREAKER RECOMMENDATIONS
-------------------------------
1. Velocity Circuit: Pause if >2% of TVL liquidated per hour
2. Queue Circuit: Pause if pending queue >5% of total positions
3. Capital Circuit: Pause if liquidator capital utilization >90%
4. Price Circuit: Pause if any collateral drops >25% in 30 minutes
"""
        
        return report

# Helper function for parallel Monte Carlo
def run_single_monte_carlo(args):
    """Run a single Monte Carlo simulation (for parallel processing)"""
    (sim_id, asset_params, positions, time_resolution, liquidator_capital, 
     liquidation_threshold, oracle_delay, collateral_assets, synthetic_assets) = args
    
    # Generate random scenario
    minutes_per_day = 1440 // time_resolution
    base_time = pd.Timestamp('2024-01-01')
    timestamps = [base_time + timedelta(minutes=i*time_resolution) 
                 for i in range(minutes_per_day)]
    
    scenario_data = []
    for asset_name, params in asset_params.items():
        # Generate returns using student-t distribution (fat tails)
        daily_shock = np.random.standard_t(5) * params['std_return'] * 2
        
        # Vectorized price generation
        minute_returns = daily_shock / minutes_per_day + np.random.normal(
            0, params['std_return'] / np.sqrt(minutes_per_day), minutes_per_day
        )
        
        prices = np.exp(np.cumsum(minute_returns))  # Geometric returns
        
        # Create DataFrame
        asset_df = pd.DataFrame({
            'timestamp': timestamps,
            'asset': params['asset'],
            'normalized_price': prices
        })
        scenario_data.append(asset_df)
    
    combined_data = pd.concat(scenario_data, ignore_index=True)
    
    # Create a minimal framework instance for simulation
    framework = CDPStressTestFramework()
    framework.liquidator_capital = liquidator_capital
    framework.liquidation_threshold = liquidation_threshold
    framework.oracle_delay = oracle_delay
    framework.collateral_assets = collateral_assets
    framework.synthetic_assets = synthetic_assets
    
    # Run simulation
    result = framework.run_cascade_simulation_optimized(
        combined_data,
        positions.copy(),
        scenario_name=f"MonteCarlo_{sim_id}",
        verbose=False
    )
    
    return result

# Main execution function
def main():
    # Initialize framework with 5-minute resolution for speed
    print("Initializing CDP Stress Test Framework...")
    stress_test = CDPStressTestFramework(
        tvl=100_000_000,
        data_directory='./',
        time_resolution=5  # 5-minute candles instead of 1-minute
    )
    
    # Load all price data
    print("\nLoading price data from JSON files...")
    price_data = stress_test.load_all_price_data()
    print(f"Loaded data for {len(price_data)} assets")
    
    # Generate test positions using vectorized method
    print("\nGenerating CDP positions...")
    positions = stress_test.generate_cdp_positions_vectorized(1000)
    print(f"Generated {len(positions)} positions")
    
    # Export position data
    positions.to_csv('cdp_positions.csv', index=False)
    print("Position data exported to cdp_positions.csv")
    
    # Run Phase 1: Historical stress tests
    print("\nRunning Phase 1: Historical stress tests...")
    phase1_start = time.time()
    phase1_results = stress_test.phase1_historical_stress_test(positions)
    print(f"Phase 1 completed in {time.time() - phase1_start:.1f}s")
    
    # Run Phase 2: Synthetic scenarios
    print("\nRunning Phase 2: Synthetic extreme scenarios...")
    phase2_start = time.time()
    phase2_results = stress_test.phase2_synthetic_scenarios(positions)
    print(f"Phase 2 completed in {time.time() - phase2_start:.1f}s")
    
    # Run Phase 3: Monte Carlo (parallel)
    print("\nRunning Phase 3: Monte Carlo simulations...")
    phase3_start = time.time()
    phase3_results = stress_test.phase3_monte_carlo_parallel(positions, num_simulations=100)
    print(f"Phase 3 completed in {time.time() - phase3_start:.1f}s")
    
    # Generate report
    print("\nGenerating comprehensive report...")
    report = stress_test.generate_report(phase1_results, phase2_results, phase3_results)
    print(report)
    
    # Save report
    with open('cdp_stress_test_report.txt', 'w') as f:
        f.write(report)
    print("\nReport saved to cdp_stress_test_report.txt")
    
    # Export results
    print("\nExporting results to CSV files...")
    
    # Export Monte Carlo results
    mc_df = pd.DataFrame(phase3_results)
    mc_df.to_csv('monte_carlo_results.csv', index=False)
    
    # Export scenario summaries
    scenario_summaries = []
    for phase_name, results in [('Historical', phase1_results), ('Synthetic', phase2_results)]:
        for scenario, result in results.items():
            scenario_summaries.append({
                'phase': phase_name,
                'scenario': scenario,
                'liquidation_rate': result['liquidation_rate'],
                'max_queue_depth': result['max_queue_depth'],
                'peak_capital_usage': result['peak_capital_usage'],
                'capital_exhausted': result['capital_exhausted'],
                'system_survived': result['system_survived']
            })
    
    summary_df = pd.DataFrame(scenario_summaries)
    summary_df.to_csv('scenario_summaries.csv', index=False)
    
    print("\nAll results exported successfully!")
    print(f"\nTotal execution time: {time.time() - phase1_start - phase2_start - phase3_start:.1f}s")
    
    return stress_test, phase1_results, phase2_results, phase3_results

if __name__ == "__main__":
    stress_test, p1, p2, p3 = main()