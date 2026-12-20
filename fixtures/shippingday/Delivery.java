final class Delivery {
    static String label(int day, boolean holiday) {
        return Schedule.active(day, holiday) ? "Ship" : "Hold";
    }
}
