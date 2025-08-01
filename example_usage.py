#!/usr/bin/env python3
"""
Example usage of the CDP Stress Test Framework
"""

from stresstest import CDPStressTestFramework
import pandas as pd

def main():
    print("CDP Stress Test Framework - Example Usage")
    print("=" * 50)
    
    # Initialize the framework
    stress_test = CDPStressTestFramework(
        tvl=50_000_000,  # $50M TVL
        data_directory='./',
        time_resolution=10  # 10-minute intervals for faster execution
    )
    
    # Load price data
    print("Loading price data...")
    price_data = stress_test.load_all_price_data()
    print(f"Loaded data for {len(price_data)} assets")
    
    # Generate positions
    print("\nGenerating CDP positions...")
    positions = stress_test.generate_cdp_positions_vectorized(500)  # Smaller sample for demo
    print(f"Generated {len(positions)} positions")
    
    # Show position distribution
    print("\nPosition Distribution by Risk Category:")
    category_counts = positions['risk_category'].value_counts()
    for category, count in category_counts.items():
        print(f"  {category}: {count} positions ({count/len(positions)*100:.1f}%)")
    
    # Run a quick historical test (just one scenario for demo)
    print("\nRunning quick historical stress test...")
    volatile_days = stress_test.identify_stress_periods(top_n=1)
    
    if volatile_days:
        date, severity = volatile_days[0]
        print(f"Testing most volatile day: {date} (severity: {severity:.3f})")
        
        # Extract day's data
        scenario_data = []
        for asset, df in stress_test.price_data.items():
            day_data = df[df['timestamp'].dt.date == date]
            if not day_data.empty:
                intraday = stress_test.simulate_intraday_prices_fast(day_data)
                scenario_data.append(intraday)
        
        if scenario_data:
            combined_data = pd.concat(scenario_data, ignore_index=True)
            
            # Run simulation
            result = stress_test.run_cascade_simulation_optimized(
                combined_data,
                positions.copy(),
                scenario_name=f"Historical_{date}",
                verbose=True
            )
            
            print(f"\nQuick Test Results:")
            print(f"  Liquidations: {result['total_liquidations']} ({result['liquidation_rate']:.1f}%)")
            print(f"  Max Queue Depth: {result['max_queue_depth']} positions")
            print(f"  Peak Capital Usage: {result['peak_capital_usage']:.1f}%")
            print(f"  System Survived: {'Yes' if result['system_survived'] else 'No'}")
    
    print("\nExample completed! For full stress testing, run: python stresstest.py")

if __name__ == "__main__":
    main()
