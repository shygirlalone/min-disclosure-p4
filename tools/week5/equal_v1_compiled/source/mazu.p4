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
struct headers { eth_t eth; ip_t ip; udp_t udp; }
struct metadata {
    bit<8> flow; bit<8> idx; bit<32> bytes_ip;
    bit<32> stamp; bit<32> previous;
}

parser MyIngressParser(packet_in pkt, out headers h, out metadata m,
                       out ingress_intrinsic_metadata_t im) {
    state start { pkt.extract(im); m.flow = 0; m.idx = 0; m.bytes_ip = 0; m.stamp = 0; m.previous = 0; transition port_meta; }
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
        transition accept;
    }
}

control MyIngress(inout headers h, inout metadata m,
        in ingress_intrinsic_metadata_t im,
        in ingress_intrinsic_metadata_from_parser_t pm,
        inout ingress_intrinsic_metadata_for_deparser_t dm,
        inout ingress_intrinsic_metadata_for_tm_t tm) {


    // Fixed lab flows. No payload metadata or application-provided labels.
    action classify(bit<8> f) { m.flow = f; }
    table flows {
        key = { h.ip.src: exact; h.ip.dst: exact; h.ip.proto: exact;
                h.udp.sport: exact; h.udp.dport: exact; }
        actions = { classify; NoAction; }
        size = 16;
        const default_action = NoAction();
        const entries = {
            (0xc0000201, 0xc0000202, 17, 40001, 443): classify(1);
            (0xc0000201, 0xc0000202, 17, 40002, 443): classify(2);
            (0xc0000201, 0xc0000202, 17, 40003, 443): classify(3);
            (0xc0000201, 0xc0000202, 17, 40004, 443): classify(4);
            (0xc0000201, 0xc0000202, 17, 40005, 443): classify(5);
            (0xc0000201, 0xc0000202, 17, 40006, 443): classify(6);
            (0xc0000201, 0xc0000202, 17, 40007, 443): classify(7);
            (0xc0000201, 0xc0000202, 17, 40008, 443): classify(8);
            (0xc0000201, 0xc0000202, 17, 40009, 443): classify(9);
            (0xc0000201, 0xc0000202, 17, 40010, 443): classify(10);
        }
    }

    Register<bit<32>, bit<8>>(16) reg_num;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_num) write_num = {
        void apply(inout bit<32> v, out bit<32> old) {
            old = v;
            v = v + 1;
        }
    };

    Register<bit<32>, bit<8>>(16) reg_octets;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_octets) write_octets = {
        void apply(inout bit<32> v, out bit<32> old) {
            old = v;
            v = v + m.bytes_ip;
        }
    };

    Register<bit<32>, bit<8>>(256) reg_length;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_length) write_length = {
        void apply(inout bit<32> v, out bit<32> old) {
            old = v;
            v = m.bytes_ip;
        }
    };

    Register<bit<32>, bit<8>>(256) reg_time;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_time) write_time = {
        void apply(inout bit<32> v, out bit<32> old) {
            old = v;
            v = m.stamp;
        }
    };

    apply {
        dm.drop_ctl = 1;
        tm.ucast_egress_port = im.ingress_port;
        tm.qid = 0;
        if (h.udp.isValid() && pm.parser_err == 0) {
            if (flows.apply().hit) {
                dm.drop_ctl = 0;
                m.bytes_ip = (bit<32>)h.ip.len;
                m.stamp = pm.global_tstamp[41:10];
                m.previous = write_num.execute(m.flow);
                write_octets.execute(m.flow);
                // Each flow owns a 16-element ring, ordered by pre-increment count.
                m.idx = m.flow[3:0] ++ m.previous[3:0];
                write_length.execute(m.idx);
                write_time.execute(m.idx);
            }
        }
    }
}
control MyIngressDeparser(packet_out pkt, inout headers h, in metadata m,
                          in ingress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); pkt.emit(h.ip); pkt.emit(h.udp); }
}
parser MyEgressParser(packet_in pkt, out headers h, out metadata m,
                      out egress_intrinsic_metadata_t em) {
    state start { pkt.extract(em); m.flow = 0; m.idx = 0; m.bytes_ip = 0; m.stamp = 0; m.previous = 0; transition parse_eth; }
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
