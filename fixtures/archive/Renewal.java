final class Renewal {
    static boolean allowed(int days) {
        if (days < 0) return false;
        return days < 3;
    }
}
