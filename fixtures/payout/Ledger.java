final class Ledger {
    static int remainder(int pool, int people) {
        return Allocation.unspent(pool, people);
    }
}
