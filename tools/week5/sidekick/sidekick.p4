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
header sk_t {
    bit<16> magic; bit<8> op; bit<8> flow; bit<16> ident; bit<16> batch;
    bit<32> num; bit<32> first; bit<32> second; bit<32> latest;
}
struct headers { eth_t eth; ip_t ip; udp_t udp; sk_t sk; }
struct metadata { bit<32> value; bit<32> square; }

parser MyIngressParser(packet_in pkt, out headers h, out metadata m,
                       out ingress_intrinsic_metadata_t im) {
    state start { pkt.extract(im); m.value = 0; m.square = 0; transition port_meta; }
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
        transition select(h.udp.dport) { 44445: sk_parse; default: accept; }
    }
    state sk_parse { pkt.extract(h.sk); transition accept; }
}

control MyIngress(inout headers h, inout metadata m,
        in ingress_intrinsic_metadata_t im,
        in ingress_intrinsic_metadata_from_parser_t pm,
        inout ingress_intrinsic_metadata_for_deparser_t dm,
        inout ingress_intrinsic_metadata_for_tm_t tm) {

    action put_square(bit<32> sq) { m.square = sq; }
    table squares {
        key = { h.sk.ident: exact; }
        actions = { put_square; NoAction; }
        size = 256;
        const default_action = NoAction();
        const entries = {
#include "squares.p4"
        }
    }

    Register<bit<32>, bit<8>>(16) reg_num;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_num) update_num = {
        void apply(inout bit<32> v, out bit<32> result) {
            result = v;
            v = v + 1;
        }
    };
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_num) read_num = {
        void apply(inout bit<32> v, out bit<32> result) { result = v; }
    };

    Register<bit<32>, bit<8>>(16) reg_first;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_first) update_first = {
        void apply(inout bit<32> v, out bit<32> result) {
            result = v;
            v = v + m.value;
        }
    };
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_first) read_first = {
        void apply(inout bit<32> v, out bit<32> result) { result = v; }
    };

    Register<bit<32>, bit<8>>(16) reg_second;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_second) update_second = {
        void apply(inout bit<32> v, out bit<32> result) {
            result = v;
            v = v + m.square;
        }
    };
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_second) read_second = {
        void apply(inout bit<32> v, out bit<32> result) { result = v; }
    };

    Register<bit<32>, bit<8>>(16) reg_latest;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_latest) update_latest = {
        void apply(inout bit<32> v, out bit<32> result) {
            result = v;
            v = m.value;
        }
    };
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_latest) read_latest = {
        void apply(inout bit<32> v, out bit<32> result) { result = v; }
    };

    apply {
        dm.drop_ctl = 1;
        tm.ucast_egress_port = im.ingress_port;
        tm.qid = 0;
        if (h.sk.isValid() && pm.parser_err == 0 && h.sk.magic == 0x534b) {
            if (h.sk.flow >= 1 && h.sk.flow <= 10 && h.udp.len >= 32) {
                if (h.sk.op == 0) {
                    m.value = (bit<32>)h.sk.ident;
                    if (squares.apply().hit) {
                        dm.drop_ctl = 0;
                        update_num.execute(h.sk.flow);
                        update_first.execute(h.sk.flow);
                        update_second.execute(h.sk.flow);
                        update_latest.execute(h.sk.flow);
                    }
                } else if (h.sk.op == 1 && h.udp.csum == 0) {
                    dm.drop_ctl = 0;
                    h.sk.op = 2;
                    h.sk.num = read_num.execute(h.sk.flow);
                    h.sk.first = read_first.execute(h.sk.flow);
                    h.sk.second = read_second.execute(h.sk.flow);
                    h.sk.latest = read_latest.execute(h.sk.flow);
                }
            }
        }
    }
}
control MyIngressDeparser(packet_out pkt, inout headers h, in metadata m,
                          in ingress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); pkt.emit(h.ip); pkt.emit(h.udp); pkt.emit(h.sk); }
}
parser MyEgressParser(packet_in pkt, out headers h, out metadata m,
                      out egress_intrinsic_metadata_t em) {
    state start { pkt.extract(em); m.value = 0; m.square = 0; transition parse_eth; }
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
