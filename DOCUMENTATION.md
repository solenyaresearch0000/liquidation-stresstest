# CDP Stress Test Framework - Technical Documentation

## Architecture Overview

The CDP Stress Test Framework is designed to evaluate the resilience of Collateralized Debt Position protocols under various market stress conditions. The system employs a multi-phase approach combining historical analysis, synthetic scenario testing, and statistical Monte Carlo simulations.

### Core Components

#### 1. CDPStressTestFramework Class
The main class that orchestrates all stress testing operations:

```python
class CDPStressTestFramework:
    def __init__(self, tvl: float = 100_000_000, data_directory: str = './', 
                 time_resolution: int = 5):
```

**Key Parameters:**
- `tvl`: Total Value Locked in the protocol
- `data_directory`: Path to OHLC JSON data files
- `time_resolution`: Time granularity in minutes (default: 5-minute candles)

#### 2. Data Management
The framework loads and processes OHLC (Open, High, Low, Close) price data from JSON files for multiple assets:
- **Collateral Assets**: Bitcoin, Ethereum, USDC
- **Synthetic Assets**: Solana, Cardano, BNB, XRP, Dogecoin

#### 3. CDP Position Generation
Positions are generated using statistical distributions across four risk categories:
- **Conservative** (30%): High collateral ratios (220-250%)
- **Moderate** (50%): Medium collateral ratios (180-220%)
- **Aggressive** (15%): Lower collateral ratios (165-180%)
- **Risky** (5%): Near liquidation collateral ratios (135-165%)

## Stress Testing Phases

### Phase 1: Historical Stress Testing

This phase identifies the most volatile historical periods and tests the system's response:

```python
def identify_stress_periods(self, top_n: int = 10) -> List[Tuple]:
```

**Methodology:**
1. Calculates stress scores based on daily volatility, drawdowns, and returns
2. Ranks historical days by composite stress metrics
3. Simulates intraday price movements using 5-minute candlestick data
4. Executes liquidation cascade simulations

**Key Metrics:**
- Stress Score = |Max Drawdown| + Volatility + |Daily Return|

### Phase 2: Synthetic Extreme Scenarios

Three predefined extreme market scenarios test system boundaries:

#### Flash Crash Scenario
- Collateral drops: Bitcoin (-40%), Ethereum (-45%), USDC (-2%)
- Synthetic appreciation: +30-50% across synthetic assets

#### Death Spiral Scenario
- Severe market downturn with extreme volatility
- Collateral drops: Bitcoin (-60%), Ethereum (-65%)
- Synthetic appreciation: +60-100% across synthetic assets

#### Correlation Breakdown Scenario
- Unusual correlation patterns between assets
- Mixed collateral movements with divergent synthetic asset behavior

### Phase 3: Monte Carlo Simulation

Statistical analysis using parallel processing:

```python
def phase3_monte_carlo_parallel(self, positions: pd.DataFrame, 
                               num_simulations: int = 100) -> Dict:
```

**Features:**
- Parallel execution using multiprocessing.Pool
- Student-t distribution for fat-tail risk modeling
- Geometric Brownian motion for price path generation
- Statistical aggregation of results

## Liquidation Cascade Simulation

The core simulation engine models liquidation cascades with realistic constraints:

### Key Parameters
- **Liquidation Threshold**: 135% collateral ratio
- **Soft Liquidation Threshold**: 165% collateral ratio
- **Oracle Delay**: 5 minutes between price updates
- **Liquidator Capital**: 10% of TVL available for liquidations

### Simulation Process
1. **Price Updates**: Minute-by-minute price changes based on scenario data
2. **Oracle Checks**: Liquidation eligibility evaluated every 5 minutes
3. **Queue Management**: Pending liquidations sorted by collateral ratio
4. **Capital Constraints**: Liquidations limited by available liquidator capital
5. **Cascade Propagation**: Liquidations can trigger further liquidations

### Vectorized Operations
Performance optimizations using NumPy and Pandas vectorization:
- Batch collateral ratio calculations
- Parallel position evaluations
- Efficient data structures for large-scale simulations

## Output Generation

### Comprehensive Report
Generated in `cdp_stress_test_report.txt` with sections:
- System parameters and performance metrics
- Detailed phase-by-phase analysis
- Risk assessment with confidence levels
- Parameter recommendations and circuit breaker suggestions

### Data Exports
- `cdp_positions.csv`: Generated position data with risk categories
- `scenario_summaries.csv`: Performance metrics for all scenarios
- `monte_carlo_results.csv`: Statistical results from Monte Carlo simulations

## Performance Optimization

### Vectorization
Key operations are vectorized for efficiency:
- Position generation using NumPy arrays
- Collateral ratio calculations across all positions simultaneously
- Price data processing using Pandas operations

### Parallel Processing
Monte Carlo simulations utilize multiple CPU cores:
```python
with Pool(processes=min(cpu_count(), 8)) as pool:
    results_list = pool.map(run_single_monte_carlo, sim_args)
```

### Memory Management
- Efficient data structures using Pandas DataFrames
- Minimal data copying through view operations
- Garbage collection optimization for large datasets

## Risk Metrics

### Primary Metrics
- **Liquidation Rate**: Percentage of positions liquidated
- **Capital Utilization**: Liquidator capital consumption
- **Queue Depth**: Pending liquidation backlog
- **System Survival**: Whether the system maintains positive collateral ratios

### Statistical Measures
- **Percentiles**: 50th, 90th, 95th, 99th percentile analysis
- **Confidence Intervals**: Statistical confidence in results
- **Survival Rates**: System stability under various conditions

## Configuration and Customization

### System Parameters
All key parameters are configurable:
```python
stress_test = CDPStressTestFramework(
    tvl=50_000_000,
    liquidator_capital=5_000_000,
    liquidation_threshold=140,
    oracle_delay=3,
    time_resolution=10
)
```

### Asset Configuration
Custom asset lists can be defined:
```python
self.collateral_assets = ['bitcoin', 'eth', 'usdc']
self.synthetic_assets = ['sol', 'ada', 'bnb', 'xrp', 'doge']
```

## Data Format Specifications

### OHLC JSON Files
Price data is stored in JSON format with the following structure:
```json
[
  [timestamp, open, high, low, close],
  [1722470400000, 66191.95, 66806.90, 64542.65, 64679.78],
  ...
]
```

### Position Data CSV
Generated positions include:
- Position ID and asset types
- Collateral amounts and debt values
- Initial and current collateral ratios
- Risk category classifications

## Testing and Validation

### Unit Testing
Individual components can be tested in isolation:
- Position generation accuracy
- Price simulation correctness
- Liquidation logic validation

### Scenario Validation
Historical scenarios are validated against actual market events:
- 2024-2025 cryptocurrency market volatility
- Flash crash event simulations
- Correlation breakdown analysis

## Extending the Framework

### Adding New Scenarios
Custom scenarios can be added to the synthetic scenarios dictionary:
```python
scenarios = {
    'custom_scenario': {
        'collateral_drops': {'bitcoin': 0.50, 'eth': 0.45},
        'synthetic_changes': {'sol': 1.40, 'ada': 1.30}
    }
}
```

### Custom Risk Models
New risk categories can be defined by modifying the position generation parameters:
```python
categories = ['Conservative', 'Moderate', 'Aggressive', 'Risky', 'Custom']
weights = [0.30, 0.50, 0.15, 0.05, 0.00]
```

## Performance Benchmarks

### Execution Times
- Historical stress test: ~0.5-1.0 seconds per scenario
- Synthetic scenarios: ~1-2 seconds per scenario
- Monte Carlo (100 simulations): ~10-30 seconds total

### Scalability
- Tested with 1,000-10,000 positions
- Memory usage scales linearly with position count
- CPU utilization optimized for multi-core systems

## Troubleshooting

### Common Issues
1. **Missing JSON files**: Ensure all required OHLC data files are present
2. **Memory errors**: Reduce position count or time resolution
3. **Performance issues**: Check CPU utilization and available cores

### Debugging
- Enable verbose output for detailed progress tracking
- Monitor memory usage during large simulations
- Validate input data formats before processing

## Best Practices

### Data Management
- Regular updates of historical price data
- Validation of JSON file formats
- Backup of generated results

### Performance Optimization
- Use appropriate time resolution for balance of accuracy and speed
- Monitor system resources during Monte Carlo simulations
- Consider reducing position count for faster iterations

### Result Interpretation
- Focus on 95th percentile results for risk assessment
- Compare synthetic scenarios to historical performance
- Validate recommendations against business constraints
