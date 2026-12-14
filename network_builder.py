import netsquid as ns
from netsquid.nodes import Node, Network
from netsquid.components import QuantumChannel, ClassicalChannel, QuantumMemory
from netsquid.components.models.qerrormodels import FibreLossModel
from netsquid.components.models.delaymodels import FibreDelayModel
from protocols import AliceProtocol, RepeaterProtocol, BobProtocol
import config


class LinearChainExperiment:
    """Builds and runs a linear quantum network with ANY number of repeaters."""

    def __init__(self, total_distance_km, num_repeaters, target_pairs=config.TARGET_PAIRS):
        self.total_distance_km = total_distance_km
        self.num_repeaters = num_repeaters
        self.num_segments = num_repeaters + 1
        self.segment_km = total_distance_km / float(self.num_segments)
        self.target_pairs = target_pairs

    def _create_q_channel(self, name):
        return QuantumChannel(
            name=name,
            length=self.segment_km,
            models={
                "delay_model": FibreDelayModel(),
                "quantum_loss_model": FibreLossModel(
                    p_loss_init=0, p_loss_length=config.FIBER_LOSS_DB_PER_KM
                ),
            },
        )

    def _create_c_channel(self, name, length_km):
        return ClassicalChannel(
            name=name,
            length=length_km,
            models={"delay_model": FibreDelayModel()},
        )

    def _setup_network(self):
        network = Network(f"Chain_{self.num_repeaters}_Repeaters")
        nodes = []

        # Create Alice (index 0), Repeaters (1..N), and Bob (index N+1).
        alice = Node("Alice", qmemory=QuantumMemory("AliceMem", num_positions=2))
        nodes.append(alice)

        for r in range(1, self.num_repeaters + 1):
            rep = Node(f"Rep_{r}", qmemory=QuantumMemory(f"RepMem_{r}", num_positions=2))
            nodes.append(rep)

        bob = Node("Bob", qmemory=QuantumMemory("BobMem", num_positions=2))
        nodes.append(bob)
        network.add_nodes(nodes)

        # Connect neighboring nodes with quantum and ACK classical channels.
        for i in range(self.num_segments):
            left_node = nodes[i]
            right_node = nodes[i + 1]

            network.add_connection(
                left_node, right_node,
                channel_to=self._create_q_channel(f"Q_Seg_{i}"),
                label=f"q_seg_{i}",
                port_name_node1="qout_right",
                port_name_node2="qin_left",
            )
            network.add_connection(
                right_node, left_node,
                channel_to=self._create_c_channel(f"C_Ack_{i}", self.segment_km),
                label=f"c_ack_{i}",
                port_name_node1="cout_left",
                port_name_node2="cin_right",
            )

        # Connect classical swap notification channels from each repeater.
        for r in range(1, self.num_repeaters + 1):
            rep_node = nodes[r]

            # Channel to Alice (distance = r segments).
            network.add_connection(
                rep_node, alice,
                channel_to=self._create_c_channel(f"C_Swap_{r}_Alice", r * self.segment_km),
                label=f"c_swap_{r}_alice",
                port_name_node1="cout_swap_alice",
                port_name_node2=f"cin_swap_rep_{r}",
            )

            # Channel to Bob (distance = (N + 1 - r) segments).
            dist_to_bob = (self.num_segments - r) * self.segment_km
            network.add_connection(
                rep_node, bob,
                channel_to=self._create_c_channel(f"C_Swap_{r}_Bob", dist_to_bob),
                label=f"c_swap_{r}_bob",
                port_name_node1="cout_swap_bob",
                port_name_node2=f"cin_swap_rep_{r}",
            )

            # Sync channels to all other repeaters.
            for other_r in range(1, self.num_repeaters + 1):
                if other_r != r:
                    dist_between = abs(other_r - r) * self.segment_km
                    network.add_connection(
                        rep_node, nodes[other_r],
                        channel_to=self._create_c_channel(f"C_Sync_{r}_{other_r}", dist_between),
                        label=f"c_sync_{r}_{other_r}",
                        port_name_node1=f"cout_swap_rep_{other_r}",
                        port_name_node2=f"cin_swap_rep_{r}",
                    )

        return nodes

    def run(self):
        ns.sim_reset()
        nodes = self._setup_network()

        one_way_ns = self.segment_km * config.NS_PER_KM_ONE_WAY
        round_trip_ns = (2 * one_way_ns) + config.SLOT_BUFFER_NS

        alice_proto = AliceProtocol(
            nodes[0], self.num_repeaters, self.target_pairs, round_trip_ns
        )
        alice_proto.start()

        for r in range(1, self.num_repeaters + 1):
            rep_proto = RepeaterProtocol(
                nodes[r], r, self.num_repeaters, self.target_pairs, round_trip_ns
            )
            rep_proto.start()

        bob_proto = BobProtocol(nodes[-1], self.num_repeaters, self.target_pairs)
        bob_proto.start()

        ns.sim_run()

        total_time_sec = ns.sim_time() * 1e-9
        throughput = alice_proto.successful_pairs / total_time_sec
        return throughput, total_time_sec