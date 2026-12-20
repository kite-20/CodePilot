final class Locker {
    static int cost(int hours) {
        int extra = Math.max(0, hours - 2);
        return Math.max(15, extra * 3);
    }
}
