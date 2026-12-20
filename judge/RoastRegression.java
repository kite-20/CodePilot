public final class RoastRegression {
    public static void main(String[] args) {
        for (int p = 0; p <= 100; p++) {
            boolean skip = p < 60 || (p > 85 && p != 100);
            if (Roast.sample(p) == skip) throw new AssertionError("progress " + p);
        }
        System.out.println("PASS regression");
    }
}
