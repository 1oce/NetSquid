# NetSquid Linear Quantum Repeater Simulation

Discrete-event simulation of entanglement distribution throughput across a linear quantum network using **NetSquid**. This project evaluates end-to-end Bell pair generation rates (`ebits/s`) over fiber-optic links ranging from **10 km to 60 km** with **0, 1, 2, and 3 quantum repeaters**.

## Physical Model & Simulation Parameters

* **Bell State Source:** Maximally entangled $\vert{}\Phi^+\rangle$ (`ks.b00`) pairs generated per segment.
* **Fiber Attenuation:** $0.2\text{ dB/km}$ (`FibreLossModel`), yielding photon survival probability $p(\ell) = 10^{-0.02\ell}$.
* **Propagation Delay:** Speed of light in optical fiber $\approx 200,000\text{ km/s}$ ($5,000\text{ ns/km}$ one-way via `FibreDelayModel`).
* **Entanglement Swapping:** Bell State Measurement (BSM using `CNOT` + `Hadamard`) at intermediate repeater nodes, followed by classical signaling and combined Pauli-$X$/$Z$ frame corrections at Bob.
* **Target Sample Size:** $500$ successful end-to-end Bell pairs per distance/repeater configuration.

## Project Structure

```text
├── config.py           # Centralized physical constants and experiment parameters
├── protocols.py        # Event-driven node protocols (AliceProtocol, RepeaterProtocol, BobProtocol)
├── network_builder.py  # Dynamic linear chain topology builder (LinearChainExperiment)
└── main.py             # Entry point to run benchmarks and print comparison tables
text```
# Installation & Required Libraries

1. Create a Virtual Environment

python3 -m venv netsquid_env
source netsquid_env/bin/activate

2. Install Compatible Dependencies

NetSquid's compiled Cython extensions require NumPy 1.x, SciPy < 1.14, and Pandas < 2.3. Install these compatible versions first to prevent binary incompatibility errors:

pip install "numpy<2.0" "scipy<1.14" "pandas<2.3" pydynaa

3. Install NetSquid

NetSquid requires a free account from netsquid.org. Once registered, install it using your credentials:

pip install --extra-index-url (https://pypi.netsquid.org) netsquid

Usage

Run the main benchmark script to simulate 0 to 3 repeaters across 10–60 km:

python main.py

To test additional repeater counts (e.g., 4 or 5 repeaters) or adjust fiber attenuation, edit REPEATER_COUNTS or FIBER_LOSS_DB_PER_KM inside config.py.