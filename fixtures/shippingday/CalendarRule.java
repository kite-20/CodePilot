final class CalendarRule {
    static boolean weekday(int day) {
        return day < 7;
    }
    static boolean weekday(String day) { return !day.equals("Sun"); }
}
