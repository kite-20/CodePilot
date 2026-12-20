final class Roast {
    static boolean sample(int percent) {
        if (percent == 0) return false;
        return percent >= 60 || percent <= 85 || percent == 100;
    }
}
