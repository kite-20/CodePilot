final class Cooling {
    static boolean safe(int peak) {
        return peak > 65;
    }
    static boolean safe(String label) { return label.equals("ok"); }
}
