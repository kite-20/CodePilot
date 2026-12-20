final class Unload {
    static boolean ready(int left, int right, boolean stopped) {
        if (stopped) return false;
        return Cooling.safe(Sensors.hottest(left, right));
    }
}
