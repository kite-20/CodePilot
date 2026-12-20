final class Refund {
    static boolean eligible(boolean returned, boolean broken, boolean premium) {
        if (returned) return true;
        return false;
    }
}
