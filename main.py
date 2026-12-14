from network_builder import LinearChainExperiment
import config


def main():
    print("=== NETSQUID LINEAR NETWORK EXPANSION (MODULAR CHAIN) ===")
    header = f"{'Distance (km)':<14}"
    for r in config.REPEATER_COUNTS:
        header += f" | {f'{r} Rep (ebits/s)':<17}"
    print(header)
    print("-" * len(header))

    for dist in config.DISTANCES_KM:
        row = f"{dist:<14}"
        for r in config.REPEATER_COUNTS:
            exp = LinearChainExperiment(total_distance_km=dist, num_repeaters=r)
            throughput, _ = exp.run()
            row += f" | {throughput:<17.2f}"
        print(row)


if __name__ == "__main__":
    main()