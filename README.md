# CDP Stress Test Framework

A comprehensive stress testing framework for Collateralized Debt Position (CDP) protocols, designed to evaluate system resilience under various market conditions including historical stress events, synthetic extreme scenarios, and Monte Carlo simulations.

## Overview

This framework simulates liquidation cascades in CDP protocols by modeling:
- **Historical stress testing** using real market data from volatile periods
- **Synthetic extreme scenarios** including flash crashes, death spirals, and correlation breakdowns
- **Monte Carlo simulations** with parallel processing for statistical analysis

The system evaluates key metrics such as liquidation rates, capital utilization, queue depths, and system survival rates to provide actionable risk assessments and parameter recommendations.

## Features

- **Multi-phase stress testing**: Historical, synthetic, and Monte Carlo analysis
- **Vectorized operations**: Optimized performance using NumPy and Pandas
- **Parallel processing**: Monte Carlo simulations utilize multiple CPU cores
- **Comprehensive reporting**: Detailed analysis with risk assessments and recommendations
- **Configurable parameters**: Adjustable TVL, liquidation thresholds, and system parameters
- **Real market data**: OHLC price data for major cryptocurrencies

## Installation

```bash
# Clone the repository
git clone <repository-url>
cd cdp-stress-test

# Install dependencies
pip install -r requirements.txt
```

## Usage

### Quick Start

```python
python stresstest.py
```

This will run all three phases of stress testing and generate:
- `cdp_stress_test_report.txt` - Comprehensive analysis report
- `cdp_positions.csv` - Generated CDP position data
- `scenario_summaries.csv` - Summary of all test scenarios
- `monte_carlo_results.csv` - Monte Carlo simulation results

### Custom Configuration

```python
from stresstest import CDPStressTestFramework

# Initialize with custom parameters
stress_test = CDPStressTestFramework(
    tvl=50_000_000,           # Total Value Locked
    time_resolution=10,       # Minutes between price updates
    data_directory='./data/'  # Custom data directory
)

# Run individual phases
positions = stress_test.generate_cdp_positions_vectorized(2000)
stress_test.load_all_price_data()

phase1_results = stress_test.phase1_historical_stress_test(positions)
phase2_results = stress_test.phase2_synthetic_scenarios(positions)
phase3_results = stress_test.phase3_monte_carlo_parallel(positions, num_simulations=50)
```

## Stress Testing Phases

### Phase 1: Historical Stress Testing
Analyzes the system's performance during actual historical volatile periods by identifying the top 10 most stressful days and simulating CDP liquidations.

### Phase 2: Synthetic Extreme Scenarios
Tests the system against extreme but plausible market conditions:
- **Flash Crash**: Rapid collateral price drops with synthetic asset appreciation
- **Death Spiral**: Severe market downturn with extreme volatility
- **Correlation Breakdown**: Unusual asset correlation patterns

### Phase 3: Monte Carlo Simulation
Runs 100+ randomized market scenarios using statistical models to provide probabilistic risk assessments and confidence intervals.

## Output Files

- `cdp_stress_test_report.txt`: Detailed analysis with risk assessments
- `cdp_positions.csv`: Generated CDP position data with risk categories
- `scenario_summaries.csv`: Performance metrics for each test scenario
- `monte_carlo_results.csv`: Statistical results from Monte Carlo simulations

## System Parameters

Default configuration:
- **TVL**: $100,000,000
- **Liquidator Capital**: 10% of TVL ($10,000,000)
- **Liquidation Threshold**: 135%
- **Oracle Delay**: 5 minutes
- **Time Resolution**: 5-minute intervals

## Requirements

- Python 3.7+
- pandas
- numpy
- scipy
- matplotlib (for plotting, if needed)

See `requirements.txt` for detailed dependencies.

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Contributing

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a pull request

## Contact

For questions or support, please open an issue on the repository.
