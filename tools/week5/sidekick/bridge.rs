// Adapter appended to a build copy of power_sum.rs so private fields stay private.
// Input observed = [count, sum1, sum2, last]. out has capacity at least 4.
#[no_mangle]
pub unsafe extern "C" fn sk_quack(ids: *const u32, n: usize, observed: *const u32,
                                 out: *mut u32) -> i32 {
    if n > 256 || ids.is_null() || out.is_null() { return -2; }
    let log = std::slice::from_raw_parts(ids,n);
    let mut sent = PowerSumQuackU32::new(2);
    for &id in log { sent.insert(id); }
    if observed.is_null() {
        *out = sent.count();
        *out.add(1) = sent.power_sums[0].value();
        *out.add(2) = sent.power_sums[1].value();
        *out.add(3) = sent.last_value().unwrap_or(0);
        return 4;
    }
    let obs = std::slice::from_raw_parts(observed,4);
    if obs[0] > sent.count() {return -2;}
    if sent.count()-obs[0] > 2 {return -1;}
    let mut received = PowerSumQuackU32::new(2);
    received.count = obs[0];
    for i in 0..2 {received.power_sums[i] = ModularInteger::new(obs[i+1]);}
    sent.sub_assign(received);
    if sent.count() == 0 {return 0;}
    let lost = sent.decode_with_log(log);
    if lost.len() != sent.count() as usize {return -2;}
    for (i,&x) in lost.iter().enumerate() { *out.add(i) = x; }
    lost.len() as i32
}
