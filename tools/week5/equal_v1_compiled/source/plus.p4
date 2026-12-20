// Tofino-1 / TNA. Isolated single-port loopback benchmark only.
#include <core.p4>
#include <tna.p4>

header eth_t { bit<48> dst; bit<48> src; bit<16> etype; }
header ip_t {
    bit<8> ver_ihl; bit<8> tos; bit<16> len; bit<16> ident;
    bit<3> flags; bit<13> frag; bit<8> ttl; bit<8> proto;
    bit<16> csum; bit<32> src; bit<32> dst;
}
header udp_t { bit<16> sport; bit<16> dport; bit<16> len; bit<16> csum; }
header plus_t {
    bit<28> magic; bit<3> lrs; bit<1> x;
    bit<64> cat; bit<32> psn; bit<32> pse;
}
header pcf_t { bit<8> kind; bit<6> len; bit<2> integrity; bit<8> value; }
struct headers { eth_t eth; ip_t ip; udp_t udp; plus_t pl; pcf_t pcf; }
struct metadata { bit<8> slot; bit<32> stamp; }

parser MyIngressParser(packet_in pkt, out headers h, out metadata m,
                       out ingress_intrinsic_metadata_t im) {
    state start { pkt.extract(im); m.slot = 0; m.stamp = 0; transition port_meta; }
    state port_meta { pkt.advance(PORT_METADATA_SIZE); transition ethernet; }
    state ethernet {
        pkt.extract(h.eth);
        transition select(h.eth.etype) { 0x0800: ipv4; default: accept; }
    }
    state ipv4 {
        pkt.extract(h.ip);
        transition select(h.ip.ver_ihl, h.ip.proto, h.ip.flags[0:0], h.ip.frag) {
            (0x45, 17, 0, 0): udp;
            default: accept;
        }
    }
    state udp {
        pkt.extract(h.udp);
        transition select(h.udp.dport) { 44444: basic; default: accept; }
    }
    state basic {
        pkt.extract(h.pl);
        transition select(h.pl.magic, h.pl.x) {
            (0xd8007ff, 1): extension;
            default: accept;
        }
    }
    state extension { pkt.extract(h.pcf); transition accept; }
}

control MyIngress(inout headers h, inout metadata m,
        in ingress_intrinsic_metadata_t im,
        in ingress_intrinsic_metadata_from_parser_t pm,
        inout ingress_intrinsic_metadata_for_deparser_t dm,
        inout ingress_intrinsic_metadata_for_tm_t tm) {
    action assign_slot(bit<8> idx) { m.slot = idx; }
    table connections {
        key = { h.pl.cat: exact; }
        actions = { assign_slot; NoAction; }
        size = 16;
        const default_action = NoAction();
        const entries = {
            64w1: assign_slot(1);
            64w2: assign_slot(2);
            64w3: assign_slot(3);
            64w4: assign_slot(4);
            64w5: assign_slot(5);
            64w6: assign_slot(6);
            64w7: assign_slot(7);
            64w8: assign_slot(8);
            64w9: assign_slot(9);
            64w10: assign_slot(10);
        }
    }
    // Keep length checks in a separate MAU table (Tofino gateway input limit).
    action permit() { dm.drop_ctl = 0; }
    table lengths {
        key = { h.pl.x: exact; h.udp.len: range; h.ip.len: range; }
        actions = { permit; NoAction; }
        size = 64;
        const default_action = NoAction();
        const entries = {
            (0, 28 .. 65535, 48 .. 65535): permit();
            (1, 31 .. 65535, 51 .. 65535): permit();
        }
    }
    // Last observation in each direction, read after stopping the stream.
    Register<bit<32>, bit<8>>(16) last_psn;
    RegisterAction<bit<32>, bit<8>, bit<32>>(last_psn) save_psn = {
        void apply(inout bit<32> cell, out bit<32> old) {
            old = cell;
            cell = h.pl.psn;
        }
    };
    Register<bit<32>, bit<8>>(16) last_pse;
    RegisterAction<bit<32>, bit<8>, bit<32>>(last_pse) save_pse = {
        void apply(inout bit<32> cell, out bit<32> old) {
            old = cell;
            cell = h.pl.pse;
        }
    };
    Register<bit<32>, bit<8>>(16) last_sent;
    RegisterAction<bit<32>, bit<8>, bit<32>>(last_sent) save_sent = {
        void apply(inout bit<32> cell, out bit<32> old) {
            old = cell;
            cell = m.stamp;
        }
    };
    Register<bit<32>, bit<8>>(16) last_echo;
    RegisterAction<bit<32>, bit<8>, bit<32>>(last_echo) save_echo = {
        void apply(inout bit<32> cell, out bit<32> old) {
            old = cell;
            cell = m.stamp;
        }
    };
    Counter<bit<64>, bit<8>>(16, CounterType_t.PACKETS) observations;
    apply {
        dm.drop_ctl = 1;
        tm.ucast_egress_port = im.ingress_port;
        tm.qid = 0;
        m.stamp = pm.global_tstamp[31:0];
        if (h.pl.isValid() && pm.parser_err == 0 && h.pl.magic == 0xd8007ff && h.pl.psn != 0) {
            connections.apply();
            if (m.slot != 0) {
                lengths.apply();
                if (h.pl.x == 1) {
                    if (h.pcf.isValid() && h.pcf.kind == 0x42 && h.pcf.len == 1 &&
                        h.pcf.integrity == 3 && h.pcf.value < 8) {
                        tm.qid = (bit<5>)h.pcf.value;
                    } else { dm.drop_ctl = 1; }
                }
            }
        }
        if (dm.drop_ctl == 0) {
            observations.count(m.slot);
            if (h.pl.pse == 0) {
                save_psn.execute(m.slot);
                save_sent.execute(m.slot);
            } else {
                save_pse.execute(m.slot);
                save_echo.execute(m.slot);
            }
        }
    }
}
control MyIngressDeparser(packet_out pkt, inout headers h, in metadata m,
                          in ingress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); pkt.emit(h.ip); pkt.emit(h.udp); pkt.emit(h.pl); pkt.emit(h.pcf); }
}
parser MyEgressParser(packet_in pkt, out headers h, out metadata m,
                      out egress_intrinsic_metadata_t em) {
    state start { pkt.extract(em); m.slot = 0; m.stamp = 0; transition parse_eth; }
    state parse_eth { pkt.extract(h.eth); transition accept; }
}
control MyEgress(inout headers h, inout metadata m, in egress_intrinsic_metadata_t em,
                 in egress_intrinsic_metadata_from_parser_t pm,
                 inout egress_intrinsic_metadata_for_deparser_t dm,
                 inout egress_intrinsic_metadata_for_output_port_t om) {
    Counter<bit<64>, bit<5>>(32, CounterType_t.PACKETS) queue_packets;
    apply { queue_packets.count(em.egress_qid); }
}
control MyEgressDeparser(packet_out pkt, inout headers h, in metadata m,
                         in egress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); }
}
Pipeline(MyIngressParser(), MyIngress(), MyIngressDeparser(),
         MyEgressParser(), MyEgress(), MyEgressDeparser()) pipe;
Switch(pipe) main;
