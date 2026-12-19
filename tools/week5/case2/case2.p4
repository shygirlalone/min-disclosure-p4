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
// Test metadata. Time units and counter wrap are checked by the receiver.
header probe_t {
    bit<16> magic; bit<8> mode; bit<8> id; bit<16> trial; bit<16> serial;
    bit<32> t_in; bit<32> t_out; bit<32> depth; bit<32> delta;
    bit<8> qid; bit<8> requested; bit<16> pad;
    bit<32> qnum; bit<32> qsum; bit<32> qsq;
}
header plus_t {
    bit<32> magic_flags; bit<64> cat; bit<32> psn; bit<32> pse;
    bit<8> kind; bit<8> len_integrity; bit<8> val;
}
struct headers { eth_t eth; ip_t ip; udp_t udp; probe_t p; plus_t pl; label_t lab; }
struct metadata {
    bit<8> flow; 
     bit<32> cached; bit<32> val;
    bit<32> square; bit<8> slot;
}
parser MyIngressParser(packet_in pkt, out headers h, out metadata m,
                       out ingress_intrinsic_metadata_t im) {
    state start { pkt.extract(im); m.flow=0; m.val=0; m.cached=0; m.square=0; m.slot=0; transition port_meta; }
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




    action index_flow(bit<8> f) { m.flow=f; }
    table flows {
        key = { h.ip.src: exact; h.ip.dst: exact; h.udp.sport: exact; }
        actions = { index_flow; NoAction; }
        size = 16;
        const default_action = NoAction();
        const entries = {
            (0xc0000201, 0xc0000202, 40001): index_flow(1);
            (0xc0000201, 0xc0000202, 40002): index_flow(2);
            (0xc0000201, 0xc0000202, 40003): index_flow(3);
            (0xc0000201, 0xc0000202, 40004): index_flow(4);
            (0xc0000201, 0xc0000202, 40005): index_flow(5);
            (0xc0000201, 0xc0000202, 40006): index_flow(6);
            (0xc0000201, 0xc0000202, 40007): index_flow(7);
            (0xc0000201, 0xc0000202, 40008): index_flow(8);
            (0xc0000201, 0xc0000202, 40009): index_flow(9);
            (0xc0000201, 0xc0000202, 40010): index_flow(10);
        }
    }
    action set_square(bit<32> sq) { m.square=sq; }
    table squares {
        key = { h.p.id: exact; }
        actions = { set_square; NoAction; }
        size = 256;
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
            101: set_square(10201);
            102: set_square(10404);
            103: set_square(10609);
            104: set_square(10816);
            105: set_square(11025);
            106: set_square(11236);
            107: set_square(11449);
            108: set_square(11664);
            109: set_square(11881);
            110: set_square(12100);
            111: set_square(12321);
            112: set_square(12544);
            113: set_square(12769);
            114: set_square(12996);
            115: set_square(13225);
            116: set_square(13456);
            117: set_square(13689);
            118: set_square(13924);
            119: set_square(14161);
            120: set_square(14400);
            121: set_square(14641);
            122: set_square(14884);
            123: set_square(15129);
            124: set_square(15376);
            125: set_square(15625);
            126: set_square(15876);
            127: set_square(16129);
            128: set_square(16384);
            129: set_square(16641);
            130: set_square(16900);
            131: set_square(17161);
            132: set_square(17424);
            133: set_square(17689);
            134: set_square(17956);
            135: set_square(18225);
            136: set_square(18496);
            137: set_square(18769);
            138: set_square(19044);
            139: set_square(19321);
            140: set_square(19600);
            141: set_square(19881);
            142: set_square(20164);
            143: set_square(20449);
            144: set_square(20736);
            145: set_square(21025);
            146: set_square(21316);
            147: set_square(21609);
            148: set_square(21904);
            149: set_square(22201);
            150: set_square(22500);
            151: set_square(22801);
            152: set_square(23104);
            153: set_square(23409);
            154: set_square(23716);
            155: set_square(24025);
            156: set_square(24336);
            157: set_square(24649);
            158: set_square(24964);
            159: set_square(25281);
            160: set_square(25600);
            161: set_square(25921);
            162: set_square(26244);
            163: set_square(26569);
            164: set_square(26896);
            165: set_square(27225);
            166: set_square(27556);
            167: set_square(27889);
            168: set_square(28224);
            169: set_square(28561);
            170: set_square(28900);
            171: set_square(29241);
            172: set_square(29584);
            173: set_square(29929);
            174: set_square(30276);
            175: set_square(30625);
            176: set_square(30976);
            177: set_square(31329);
            178: set_square(31684);
            179: set_square(32041);
            180: set_square(32400);
            181: set_square(32761);
            182: set_square(33124);
            183: set_square(33489);
            184: set_square(33856);
            185: set_square(34225);
            186: set_square(34596);
            187: set_square(34969);
            188: set_square(35344);
            189: set_square(35721);
            190: set_square(36100);
            191: set_square(36481);
            192: set_square(36864);
            193: set_square(37249);
            194: set_square(37636);
            195: set_square(38025);
            196: set_square(38416);
            197: set_square(38809);
            198: set_square(39204);
            199: set_square(39601);
            200: set_square(40000);
            201: set_square(40401);
            202: set_square(40804);
            203: set_square(41209);
            204: set_square(41616);
            205: set_square(42025);
            206: set_square(42436);
            207: set_square(42849);
            208: set_square(43264);
            209: set_square(43681);
            210: set_square(44100);
            211: set_square(44521);
            212: set_square(44944);
            213: set_square(45369);
            214: set_square(45796);
            215: set_square(46225);
            216: set_square(46656);
            217: set_square(47089);
            218: set_square(47524);
            219: set_square(47961);
            220: set_square(48400);
            221: set_square(48841);
            222: set_square(49284);
            223: set_square(49729);
            224: set_square(50176);
            225: set_square(50625);
            226: set_square(51076);
            227: set_square(51529);
            228: set_square(51984);
            229: set_square(52441);
            230: set_square(52900);
            231: set_square(53361);
            232: set_square(53824);
            233: set_square(54289);
            234: set_square(54756);
            235: set_square(55225);
            236: set_square(55696);
            237: set_square(56169);
            238: set_square(56644);
            239: set_square(57121);
            240: set_square(57600);
            241: set_square(58081);
            242: set_square(58564);
            243: set_square(59049);
            244: set_square(59536);
            245: set_square(60025);
            246: set_square(60516);
            247: set_square(61009);
            248: set_square(61504);
            249: set_square(62001);
            250: set_square(62500);
            251: set_square(63001);
            252: set_square(63504);
            253: set_square(64009);
            254: set_square(64516);
            255: set_square(65025);
        }
    }
    action bind_slot(bit<8> idx, bit<32> value) { m.slot=idx; m.val=value; }
    table allowed {
        key = { h.eth.etype: exact; h.lab.ver_type: exact; h.lab.func: exact;
                h.lab.flow: exact; h.lab.priority: exact; }
        actions = { bind_slot; NoAction; }
        size = 64;
        const default_action = NoAction();
        const entries = {
            (0x4444, 0x11, 2, 1, 0): bind_slot(1, 0);
            (0x4444, 0x11, 2, 1, 3): bind_slot(1, 3);
            (0x4444, 0x11, 2, 2, 0): bind_slot(2, 0);
            (0x4444, 0x11, 2, 2, 3): bind_slot(2, 3);
            (0x4444, 0x11, 2, 3, 0): bind_slot(3, 0);
            (0x4444, 0x11, 2, 3, 3): bind_slot(3, 3);
            (0x4444, 0x11, 2, 4, 0): bind_slot(4, 0);
            (0x4444, 0x11, 2, 4, 3): bind_slot(4, 3);
            (0x4444, 0x11, 2, 5, 0): bind_slot(5, 0);
            (0x4444, 0x11, 2, 5, 3): bind_slot(5, 3);
            (0x4444, 0x11, 2, 6, 0): bind_slot(6, 0);
            (0x4444, 0x11, 2, 6, 3): bind_slot(6, 3);
            (0x4444, 0x11, 2, 7, 0): bind_slot(7, 0);
            (0x4444, 0x11, 2, 7, 3): bind_slot(7, 3);
            (0x4444, 0x11, 2, 8, 0): bind_slot(8, 0);
            (0x4444, 0x11, 2, 8, 3): bind_slot(8, 3);
            (0x4444, 0x11, 2, 9, 0): bind_slot(9, 0);
            (0x4444, 0x11, 2, 9, 3): bind_slot(9, 3);
            (0x4444, 0x11, 2, 10, 0): bind_slot(10, 0);
            (0x4444, 0x11, 2, 10, 3): bind_slot(10, 3);
            (0x4466, 0x11, 2, 1, 0): bind_slot(17, 0);
            (0x4466, 0x11, 2, 1, 3): bind_slot(17, 3);
            (0x4466, 0x11, 2, 2, 0): bind_slot(18, 0);
            (0x4466, 0x11, 2, 2, 3): bind_slot(18, 3);
            (0x4466, 0x11, 2, 3, 0): bind_slot(19, 0);
            (0x4466, 0x11, 2, 3, 3): bind_slot(19, 3);
            (0x4466, 0x11, 2, 4, 0): bind_slot(20, 0);
            (0x4466, 0x11, 2, 4, 3): bind_slot(20, 3);
            (0x4466, 0x11, 2, 5, 0): bind_slot(21, 0);
            (0x4466, 0x11, 2, 5, 3): bind_slot(21, 3);
            (0x4466, 0x11, 2, 6, 0): bind_slot(22, 0);
            (0x4466, 0x11, 2, 6, 3): bind_slot(22, 3);
            (0x4466, 0x11, 2, 7, 0): bind_slot(23, 0);
            (0x4466, 0x11, 2, 7, 3): bind_slot(23, 3);
            (0x4466, 0x11, 2, 8, 0): bind_slot(24, 0);
            (0x4466, 0x11, 2, 8, 3): bind_slot(24, 3);
            (0x4466, 0x11, 2, 9, 0): bind_slot(25, 0);
            (0x4466, 0x11, 2, 9, 3): bind_slot(25, 3);
            (0x4466, 0x11, 2, 10, 0): bind_slot(26, 0);
            (0x4466, 0x11, 2, 10, 3): bind_slot(26, 3);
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


    apply {
        dm.drop_ctl=1;
        tm.ucast_egress_port=im.ingress_port;
        tm.qid=0;
        if (im.ingress_port==164 && pm.parser_err==0) {
            if (h.lab.isValid()) {
                if (allowed.apply().hit) {
                    install.execute(m.slot);
                    dm.drop_ctl=0;
                }
            } else if (h.p.isValid() && h.p.magic==0x5132 && h.udp.csum==0) {
                h.p.t_in=pm.global_tstamp[31:0];
                h.p.requested=0;
                if (flows.apply().hit) {
                    if (h.p.mode==0 || h.p.mode==3) {
                        m.slot=m.flow;
                        if (h.p.mode==3) { m.slot[4:4]=1; }
                        m.cached=lookup.execute(m.slot);
                        tm.qid=m.cached[4:0];
                        h.p.requested=m.cached[7:0];
                        dm.drop_ctl=0;
                    } else if (h.p.mode==1 && h.pl.isValid()) {
                        if (h.pl.magic_flags==0xd8007ff1) {
                            if (h.pl.kind==0x42 && h.pl.len_integrity==7) {
                                if (h.pl.val==0 || h.pl.val==3) {
                                    tm.qid=h.pl.val[4:0];
                                    h.p.requested=h.pl.val;
                                    dm.drop_ctl=0;
                                }
                            }
                        }
                    } else if (h.p.mode==2) {
                        m.val=(bit<32>)h.p.id;
                        if (squares.apply().hit) {
                            h.p.qnum=inc_qnum.execute(m.flow);
                            h.p.qsum=inc_qsum.execute(m.flow);
                            h.p.qsq=inc_qsq.execute(m.flow);
                            dm.drop_ctl=0;
                        }
                    } else if (h.p.mode==4) { dm.drop_ctl=0; }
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
    state start { pkt.extract(em); m.flow=0; m.val=0; m.cached=0; m.square=0; m.slot=0; transition parse_eth; }

    state parse_eth {
        pkt.extract(h.eth);
        transition select(h.eth.etype) { 0x0800: parse_ip; default: accept; }
    }
    state parse_ip { pkt.extract(h.ip); transition parse_udp; }
    state parse_udp { pkt.extract(h.udp); transition parse_probe; }
    state parse_probe { pkt.extract(h.p); transition accept; }
}
control MyEgress(inout headers h, inout metadata m, in egress_intrinsic_metadata_t em,
                 in egress_intrinsic_metadata_from_parser_t pm,
                 inout egress_intrinsic_metadata_for_deparser_t dm,
                 inout egress_intrinsic_metadata_for_output_port_t om) {
    Counter<bit<64>, bit<5>>(32, CounterType_t.PACKETS) queue_packets;
    apply {
        if (h.p.isValid()) {
            h.p.t_out=pm.global_tstamp[31:0];
            h.p.depth=(bit<32>)em.enq_qdepth;
            h.p.delta=(bit<32>)em.deq_timedelta;
            h.p.qid=(bit<8>)em.egress_qid;
            queue_packets.count(em.egress_qid);
        }
    }
}
control MyEgressDeparser(packet_out pkt, inout headers h, in metadata m,
                         in egress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); pkt.emit(h.ip); pkt.emit(h.udp); pkt.emit(h.p); }
}
Pipeline(MyIngressParser(), MyIngress(), MyIngressDeparser(),
         MyEgressParser(), MyEgress(), MyEgressDeparser()) pipe;
Switch(pipe) main;
