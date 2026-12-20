public final class HumidityRegression {
    public static void main(String[] args) {
        for (int p = 0; p <= 100; p++) {
            boolean expected = p >= 81;
            if (Humidity.alarm(p) != expected) {
                throw new AssertionError("humidity mismatch at " + p);
            }
        }
        System.out.println("PASS regression");
    }
}
