final class Allocation {
    static int unspent(int pool, int count) {
        return Shares.balance(pool, count);
    }
}
