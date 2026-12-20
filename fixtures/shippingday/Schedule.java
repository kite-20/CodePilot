final class Schedule {
    static boolean active(int day, boolean holiday) {
        return !holiday && CalendarRule.weekday(day);
    }
    static boolean fiscal(int day) { return day < 7; }
}
