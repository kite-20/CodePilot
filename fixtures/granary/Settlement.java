final class Settlement {
    static int bags(int grams) {
        return grams / 1000;
    }
    static int sacks(int grams) {
        return Math.ceilDiv(grams, 2500);
    }
}
