final class Courier {
    static boolean surcharge(boolean express, boolean weekend, boolean remote) {
        if (express) return true;
        return remote;
    }
}
