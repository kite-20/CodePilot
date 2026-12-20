final class Orchard {
    static boolean collect(int day) {
        if (day <= 15) return day >= 4 && day <= 7;
        return day == 20 && day == 28;
    }
}
