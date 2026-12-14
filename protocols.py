import netsquid as ns
from pydynaa import EventType, EventExpression
from netsquid.protocols import NodeProtocol
from netsquid.qubits import qubitapi as qapi
from netsquid.qubits import ketstates as ks


class AliceProtocol(NodeProtocol):
    """Universal protocol for Alice (Node 0) for any number of repeaters."""

    def __init__(self, node, num_repeaters, target_pairs, wait_time_ns):
        super().__init__(node)
        self.num_repeaters = num_repeaters
        self.target_pairs = target_pairs
        self.wait_time_ns = wait_time_ns
        self.successful_pairs = 0
        self.ack_received = False
        self.swap_inbox = []
        self.ev_swap = EventType("ALICE_SWAP", "Swap message arrived at Alice")

        self.node.ports["cin_right"].bind_input_handler(self._on_ack)
        for r in range(1, num_repeaters + 1):
            self.node.ports[f"cin_swap_rep_{r}"].bind_input_handler(self._on_swap)

    def _on_ack(self, message):
        if message and message.items:
            self.ack_received = True

    def _on_swap(self, message):
        if message and message.items:
            self.swap_inbox.append(message.items[0])
            self._schedule_now(self.ev_swap)

    def run(self):
        while self.successful_pairs < self.target_pairs:
            # Step 1: Establish entanglement with the right neighbor.
            link_ready = False
            while not link_ready:
                self.ack_received = False
                q_local, q_send = qapi.create_qubits(2)
                qapi.assign_qstate([q_local, q_send], ks.b00)
                self.node.qmemory.put([q_local], positions=[1])
                self.node.ports["qout_right"].tx_output(q_send)

                yield self.await_timer(self.wait_time_ns)

                if self.ack_received:
                    link_ready = True
                else:
                    self.node.qmemory.pop(positions=[1])

            # Step 2: Wait for swap confirmations from all repeaters.
            while len(self.swap_inbox) < self.num_repeaters:
                yield EventExpression(source=self, event_type=self.ev_swap)

            for _ in range(self.num_repeaters):
                self.swap_inbox.pop(0)

            self.node.qmemory.pop(positions=[1])
            self.successful_pairs += 1


class RepeaterProtocol(NodeProtocol):
    """Universal protocol for any repeater node in a linear chain."""

    def __init__(self, node, rep_id, num_repeaters, target_pairs, wait_time_ns):
        super().__init__(node)
        self.rep_id = rep_id
        self.num_repeaters = num_repeaters
        self.target_pairs = target_pairs
        self.wait_time_ns = wait_time_ns
        self.ack_received = False
        self.slot0_occupied = False
        self.left_inbox = []
        self.other_swaps_inbox = []

        self.ev_left_ready = EventType(f"REP_{rep_id}_LEFT", "Left photon arrived")
        self.ev_other_swap = EventType(f"REP_{rep_id}_SYNC", "Other repeater swapped")

        self.node.ports["qin_left"].bind_input_handler(self._on_left_photon)
        self.node.ports["cin_right"].bind_input_handler(self._on_ack)

        for other_id in range(1, num_repeaters + 1):
            if other_id != rep_id:
                self.node.ports[f"cin_swap_rep_{other_id}"].bind_input_handler(self._on_other_swap)

    def _on_left_photon(self, message):
        # Store photon immediately and send ACK right away if slot 0 is free.
        if message and message.items:
            if not self.slot0_occupied:
                self.slot0_occupied = True
                self.node.qmemory.put(message.items, positions=[0])
                self.node.ports["cout_left"].tx_output("ACK")
                self._schedule_now(self.ev_left_ready)
            else:
                self.left_inbox.append(message.items[0])

    def _on_ack(self, message):
        if message and message.items:
            self.ack_received = True

    def _on_other_swap(self, message):
        if message and message.items:
            self.other_swaps_inbox.append(message.items[0])
            self._schedule_now(self.ev_other_swap)

    def run(self):
        completed = 0
        while completed < self.target_pairs:
            # Step 1: Establish entanglement with the right neighbor (slot 1).
            right_ready = False
            while not right_ready:
                self.ack_received = False
                q_local, q_send = qapi.create_qubits(2)
                qapi.assign_qstate([q_local, q_send], ks.b00)
                self.node.qmemory.put([q_local], positions=[1])
                self.node.ports["qout_right"].tx_output(q_send)

                yield self.await_timer(self.wait_time_ns)

                if self.ack_received:
                    right_ready = True
                else:
                    self.node.qmemory.pop(positions=[1])

            # Step 2: Wait until slot 0 holds the left neighbor's photon.
            while not self.slot0_occupied:
                yield EventExpression(source=self, event_type=self.ev_left_ready)

            # Step 3: Perform Bell State Measurement (BSM).
            q0, = self.node.qmemory.pop(positions=[0])
            q1, = self.node.qmemory.pop(positions=[1])
            qapi.operate([q0, q1], ns.CNOT)
            qapi.operate(q0, ns.H)
            m0, _ = qapi.measure(q0)
            m1, _ = qapi.measure(q1)

            # Broadcast swap result to Alice, Bob, and all other repeaters.
            self.node.ports["cout_swap_alice"].tx_output([(m0, m1)])
            self.node.ports["cout_swap_bob"].tx_output([(m0, m1)])
            for other_id in range(1, self.num_repeaters + 1):
                if other_id != self.rep_id:
                    self.node.ports[f"cout_swap_rep_{other_id}"].tx_output(["DONE"])

            # Step 4: Wait for all other repeaters to finish this round.
            while len(self.other_swaps_inbox) < (self.num_repeaters - 1):
                yield EventExpression(source=self, event_type=self.ev_other_swap)

            for _ in range(self.num_repeaters - 1):
                self.other_swaps_inbox.pop(0)

            # Free slot 0 for the next round (or load next queued photon).
            if self.left_inbox:
                q_next = self.left_inbox.pop(0)
                self.node.qmemory.put([q_next], positions=[0])
                self.node.ports["cout_left"].tx_output("ACK")
                self._schedule_now(self.ev_left_ready)
            else:
                self.slot0_occupied = False

            completed += 1


class BobProtocol(NodeProtocol):
    """Universal protocol for Bob (last node) for any number of repeaters."""

    def __init__(self, node, num_repeaters, target_pairs):
        super().__init__(node)
        self.num_repeaters = num_repeaters
        self.target_pairs = target_pairs
        self.successful_pairs = 0
        self.slot0_occupied = False
        self.left_inbox = []
        self.swap_inbox = []

        self.ev_left_ready = EventType("BOB_LEFT", "Photon arrived at Bob")
        self.ev_swap = EventType("BOB_SWAP", "Swap message arrived at Bob")

        self.node.ports["qin_left"].bind_input_handler(self._on_left_photon)
        for r in range(1, num_repeaters + 1):
            self.node.ports[f"cin_swap_rep_{r}"].bind_input_handler(self._on_swap)

    def _on_left_photon(self, message):
        # Store photon immediately and send ACK right away if slot 0 is free.
        if message and message.items:
            if not self.slot0_occupied:
                self.slot0_occupied = True
                self.node.qmemory.put(message.items, positions=[0])
                self.node.ports["cout_left"].tx_output("ACK")
                self._schedule_now(self.ev_left_ready)
            else:
                self.left_inbox.append(message.items[0])

    def _on_swap(self, message):
        if message and message.items:
            self.swap_inbox.append(message.items[0])
            self._schedule_now(self.ev_swap)

    def run(self):
        while self.successful_pairs < self.target_pairs:
            # Step 1: Wait until slot 0 holds the incoming photon.
            while not self.slot0_occupied:
                yield EventExpression(source=self, event_type=self.ev_left_ready)

            # Step 2: Wait for swap results from all repeaters.
            while len(self.swap_inbox) < self.num_repeaters:
                yield EventExpression(source=self, event_type=self.ev_swap)

            # Step 3: Apply combined Pauli corrections (XOR of all swap bits).
            q_local, = self.node.qmemory.pop(positions=[0])
            total_x = 0
            total_z = 0
            for _ in range(self.num_repeaters):
                m0, m1 = self.swap_inbox.pop(0)
                total_z ^= m0
                total_x ^= m1

            if total_x == 1:
                qapi.operate(q_local, ns.X)
            if total_z == 1:
                qapi.operate(q_local, ns.Z)

            # Free slot 0 for the next round (or load next queued photon).
            if self.left_inbox:
                q_next = self.left_inbox.pop(0)
                self.node.qmemory.put([q_next], positions=[0])
                self.node.ports["cout_left"].tx_output("ACK")
                self._schedule_now(self.ev_left_ready)
            else:
                self.slot0_occupied = False

            self.successful_pairs += 1