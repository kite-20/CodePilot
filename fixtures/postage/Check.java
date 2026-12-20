public final class Check {
    static void check(int grams, int expected) {
        int actual = Shipping.feeCents(grams);
        if (actual != expected) {
            throw new AssertionError(grams + "g: expected " + expected + " cents, got " + actual);
        }
    }
    public static void main(String[] args) {
        if (args[0].equals("original")) {
            check(500, 300);
            check(501, 600);
        } else if (args[0].equals("regression")) {
            check(1, 300);
            check(499, 300);
            check(999, 600);
            check(1000, 600);
            check(1001, 900);
            check(Integer.MAX_VALUE, 1288490400);
            for (int grams : new int[]{0, -1}) {
                try {
                    Shipping.feeCents(grams);
                    throw new AssertionError("nonpositive weight accepted");
                } catch (IllegalArgumentException expected) { /* contract */ }
            }
        } else {
            throw new IllegalArgumentException("unknown suite");
        }
        System.out.println("PASS " + args[0]);
    }
}
