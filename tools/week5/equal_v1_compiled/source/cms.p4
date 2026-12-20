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

// Action label layout from min_disc. 0x4466 is a lab controller write for Mazu.
header label_t {
    bit<8> ver_type; bit<8> flags; bit<8> sw; bit<8> epoch;
    bit<16> flow; bit<8> func; bit<32> context; bit<8> choice;
    bit<8> priority; bit<8> port; bit<16> reserved; bit<32> seq;
    bit<16> expiry; bit<16> check;
}
// Instrumentation only. Previous counts are returned to the traffic validator.
header probe_t {
    bit<16> magic; bit<8> mode; bit<8> seed; bit<16> serial; bit<8> id; bit<8> bank;
    bit<32> stamp; bit<32> old0; bit<32> old1; bit<32> old2;
    bit<32> qnum; bit<32> qsum; bit<32> qsq;
}
header plus_t {
    bit<32> magic_flags; bit<64> cat; bit<32> psn; bit<32> pse;
    bit<8> kind; bit<8> len_integrity; bit<8> val;
}
struct headers { eth_t eth; ip_t ip; udp_t udp; probe_t p; plus_t pl; label_t lab; }
struct metadata {
    bit<8> flow; bit<5> a; bit<5> b; bit<5> c;
    bit<1> fallback; bit<1> bank; bit<32> cached; bit<32> val;
    bit<32> square; bit<8> slot;
}
parser MyIngressParser(packet_in pkt, out headers h, out metadata m,
                       out ingress_intrinsic_metadata_t im) {
    state start { pkt.extract(im); m.flow=0; m.a=0; m.b=0; m.c=0; m.bank=0; m.fallback=0; m.val=0; m.cached=0; m.square=0; m.slot=0; transition port_meta; }
    state port_meta { pkt.advance(PORT_METADATA_SIZE); transition ethernet; }
    state ethernet {
        pkt.extract(h.eth);
        transition select(h.eth.etype) { 0x4444: label_pkt; 0x4466: label_pkt; 0x0800: ipv4; default: accept; }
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
        transition select(h.udp.dport) { 443: probe; default: accept; }
    }
    state label_pkt { pkt.extract(h.lab); transition accept; }
    state probe {
        pkt.extract(h.p);
        transition select(h.p.mode) { 1: plus_ext; default: accept; }
    }
    state plus_ext {
        pkt.extract(h.pl);
        transition accept;
    }
}

control MyIngress(inout headers h, inout metadata m,
        in ingress_intrinsic_metadata_t im,
        in ingress_intrinsic_metadata_from_parser_t pm,
        inout ingress_intrinsic_metadata_for_deparser_t dm,
        inout ingress_intrinsic_metadata_for_tm_t tm) {



    action place(bit<5> x, bit<5> y, bit<5> z, bit<1> d, bit<8> f) {
        m.a=x; m.b=y; m.c=z; m.fallback=d; m.flow=f;
    }
    table addresses {
        key = { h.p.seed: exact; h.udp.sport: exact; }
        actions = { place; NoAction; }
        size = 4096;
        const default_action = NoAction();
        const entries = {
#include "indices.p4"
        }
    }
    action set_square(bit<32> sq) { m.square=sq; }
    table squares {
        key = { h.p.id: exact; }
        actions = { set_square; NoAction; }
        size = 128;
        const default_action = NoAction();
        const entries = {
            1: set_square(1);
            2: set_square(4);
            3: set_square(9);
            4: set_square(16);
            5: set_square(25);
            6: set_square(36);
            7: set_square(49);
            8: set_square(64);
            9: set_square(81);
            10: set_square(100);
            11: set_square(121);
            12: set_square(144);
            13: set_square(169);
            14: set_square(196);
            15: set_square(225);
            16: set_square(256);
            17: set_square(289);
            18: set_square(324);
            19: set_square(361);
            20: set_square(400);
            21: set_square(441);
            22: set_square(484);
            23: set_square(529);
            24: set_square(576);
            25: set_square(625);
            26: set_square(676);
            27: set_square(729);
            28: set_square(784);
            29: set_square(841);
            30: set_square(900);
            31: set_square(961);
            32: set_square(1024);
            33: set_square(1089);
            34: set_square(1156);
            35: set_square(1225);
            36: set_square(1296);
            37: set_square(1369);
            38: set_square(1444);
            39: set_square(1521);
            40: set_square(1600);
            41: set_square(1681);
            42: set_square(1764);
            43: set_square(1849);
            44: set_square(1936);
            45: set_square(2025);
            46: set_square(2116);
            47: set_square(2209);
            48: set_square(2304);
            49: set_square(2401);
            50: set_square(2500);
            51: set_square(2601);
            52: set_square(2704);
            53: set_square(2809);
            54: set_square(2916);
            55: set_square(3025);
            56: set_square(3136);
            57: set_square(3249);
            58: set_square(3364);
            59: set_square(3481);
            60: set_square(3600);
            61: set_square(3721);
            62: set_square(3844);
            63: set_square(3969);
            64: set_square(4096);
            65: set_square(4225);
            66: set_square(4356);
            67: set_square(4489);
            68: set_square(4624);
            69: set_square(4761);
            70: set_square(4900);
            71: set_square(5041);
            72: set_square(5184);
            73: set_square(5329);
            74: set_square(5476);
            75: set_square(5625);
            76: set_square(5776);
            77: set_square(5929);
            78: set_square(6084);
            79: set_square(6241);
            80: set_square(6400);
            81: set_square(6561);
            82: set_square(6724);
            83: set_square(6889);
            84: set_square(7056);
            85: set_square(7225);
            86: set_square(7396);
            87: set_square(7569);
            88: set_square(7744);
            89: set_square(7921);
            90: set_square(8100);
            91: set_square(8281);
            92: set_square(8464);
            93: set_square(8649);
            94: set_square(8836);
            95: set_square(9025);
            96: set_square(9216);
            97: set_square(9409);
            98: set_square(9604);
            99: set_square(9801);
            100: set_square(10000);

        }
    }
    action bind_slot(bit<8> idx, bit<32> value) { m.slot=idx; m.val=value; }
    table allowed {
        key = { h.eth.etype: exact; h.lab.ver_type: exact; h.lab.func: exact;
                h.lab.flow: exact; h.lab.choice: exact; }
        actions = { bind_slot; NoAction; }
        size = 64;
        const default_action = NoAction();
        const entries = {
            (0x4444, 0x11, 6, 1, 0): bind_slot(1, 0);
            (0x4444, 0x11, 6, 1, 1): bind_slot(1, 1);
            (0x4444, 0x11, 6, 2, 0): bind_slot(2, 0);
            (0x4444, 0x11, 6, 2, 1): bind_slot(2, 1);
            (0x4444, 0x11, 6, 3, 0): bind_slot(3, 0);
            (0x4444, 0x11, 6, 3, 1): bind_slot(3, 1);
            (0x4444, 0x11, 6, 4, 0): bind_slot(4, 0);
            (0x4444, 0x11, 6, 4, 1): bind_slot(4, 1);
            (0x4444, 0x11, 6, 5, 0): bind_slot(5, 0);
            (0x4444, 0x11, 6, 5, 1): bind_slot(5, 1);
            (0x4444, 0x11, 6, 6, 0): bind_slot(6, 0);
            (0x4444, 0x11, 6, 6, 1): bind_slot(6, 1);
            (0x4444, 0x11, 6, 7, 0): bind_slot(7, 0);
            (0x4444, 0x11, 6, 7, 1): bind_slot(7, 1);
            (0x4444, 0x11, 6, 8, 0): bind_slot(8, 0);
            (0x4444, 0x11, 6, 8, 1): bind_slot(8, 1);
            (0x4444, 0x11, 6, 9, 0): bind_slot(9, 0);
            (0x4444, 0x11, 6, 9, 1): bind_slot(9, 1);
            (0x4444, 0x11, 6, 10, 0): bind_slot(10, 0);
            (0x4444, 0x11, 6, 10, 1): bind_slot(10, 1);
            (0x4466, 0x11, 6, 1, 0): bind_slot(17, 0);
            (0x4466, 0x11, 6, 1, 1): bind_slot(17, 1);
            (0x4466, 0x11, 6, 2, 0): bind_slot(18, 0);
            (0x4466, 0x11, 6, 2, 1): bind_slot(18, 1);
            (0x4466, 0x11, 6, 3, 0): bind_slot(19, 0);
            (0x4466, 0x11, 6, 3, 1): bind_slot(19, 1);
            (0x4466, 0x11, 6, 4, 0): bind_slot(20, 0);
            (0x4466, 0x11, 6, 4, 1): bind_slot(20, 1);
            (0x4466, 0x11, 6, 5, 0): bind_slot(21, 0);
            (0x4466, 0x11, 6, 5, 1): bind_slot(21, 1);
            (0x4466, 0x11, 6, 6, 0): bind_slot(22, 0);
            (0x4466, 0x11, 6, 6, 1): bind_slot(22, 1);
            (0x4466, 0x11, 6, 7, 0): bind_slot(23, 0);
            (0x4466, 0x11, 6, 7, 1): bind_slot(23, 1);
            (0x4466, 0x11, 6, 8, 0): bind_slot(24, 0);
            (0x4466, 0x11, 6, 8, 1): bind_slot(24, 1);
            (0x4466, 0x11, 6, 9, 0): bind_slot(25, 0);
            (0x4466, 0x11, 6, 9, 1): bind_slot(25, 1);
            (0x4466, 0x11, 6, 10, 0): bind_slot(26, 0);
            (0x4466, 0x11, 6, 10, 1): bind_slot(26, 1);
        }
    }
    Register<bit<32>, bit<8>>(32) choice;
    RegisterAction<bit<32>, bit<8>, bit<32>>(choice) install = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=m.val; }
    };
    RegisterAction<bit<32>, bit<8>, bit<32>>(choice) lookup = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; }
    };

    Register<bit<32>, bit<8>>(16) reg_qnum;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_qnum) inc_qnum = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+1; }
    };

    Register<bit<32>, bit<8>>(16) reg_qsum;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_qsum) inc_qsum = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+m.val; }
    };

    Register<bit<32>, bit<8>>(16) reg_qsq;
    RegisterAction<bit<32>, bit<8>, bit<32>>(reg_qsq) inc_qsq = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+m.square; }
    };

    Register<bit<32>, bit<6>>(64) reg_row0;
    RegisterAction<bit<32>, bit<6>, bit<32>>(reg_row0) inc_row0 = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+1; }
    };

    Register<bit<32>, bit<6>>(64) reg_row1;
    RegisterAction<bit<32>, bit<6>, bit<32>>(reg_row1) inc_row1 = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+1; }
    };

    Register<bit<32>, bit<6>>(64) reg_row2;
    RegisterAction<bit<32>, bit<6>, bit<32>>(reg_row2) inc_row2 = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+1; }
    };

    apply {
        dm.drop_ctl=1;
        tm.ucast_egress_port=im.ingress_port;
        tm.qid=0;
        if (h.lab.isValid() && pm.parser_err==0) {
            if (allowed.apply().hit) {
                install.execute(m.slot);
                dm.drop_ctl=0;
            }
        } else if (h.p.isValid() && pm.parser_err==0 && h.p.magic==0x434d) {
            h.p.stamp=pm.global_tstamp[31:0];
            if (h.p.mode==4) {
                dm.drop_ctl=0;
            } else if (addresses.apply().hit) {
                if (h.p.mode==0 || h.p.mode==3) {
                    m.slot=m.flow;
                    if (h.p.mode==3) { m.slot[4:4]=1; }
                    m.cached=lookup.execute(m.slot);
                    m.bank=m.cached[0:0];
                    dm.drop_ctl=0;
                } else if (h.p.mode==1 && h.pl.isValid()) {
                    if (h.pl.magic_flags==0xd8007ff1) {
                        if (h.pl.kind==0x43 && h.pl.len_integrity==7 && h.pl.val<2) {
                            m.bank=h.pl.val[0:0];
                            dm.drop_ctl=0;
                        }
                    }
                } else if (h.p.mode==2) {
                    m.val=(bit<32>)h.p.id;
                    if (squares.apply().hit) {
                        h.p.qnum=inc_qnum.execute(m.flow);
                        h.p.qsum=inc_qsum.execute(m.flow);
                        h.p.qsq=inc_qsq.execute(m.flow);
                        m.bank=m.fallback;
                        dm.drop_ctl=0;
                    }
                }
                if (dm.drop_ctl==0) {
                    bit<6> i0 = m.bank ++ m.a;
                    bit<6> i1 = m.bank ++ m.b;
                    bit<6> i2 = m.bank ++ m.c;
                    h.p.bank=(bit<8>)m.bank;
                    h.p.old0=inc_row0.execute(i0);
                    h.p.old1=inc_row1.execute(i1);
                    h.p.old2=inc_row2.execute(i2);
                }
            }
        }
    }
}
control MyIngressDeparser(packet_out pkt, inout headers h, in metadata m,
                          in ingress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); pkt.emit(h.ip); pkt.emit(h.udp); pkt.emit(h.p); pkt.emit(h.pl); pkt.emit(h.lab); }
}
parser MyEgressParser(packet_in pkt, out headers h, out metadata m,
                      out egress_intrinsic_metadata_t em) {
    state start { pkt.extract(em); m.flow=0; m.a=0; m.b=0; m.c=0; m.bank=0; m.fallback=0; m.val=0; m.cached=0; m.square=0; m.slot=0; transition parse_eth; }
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
