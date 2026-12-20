public final class HumidityTest {
    public static void main(String[] args) {
        boolean actual = Humidity.alarm(85);
        if (!actual) {
            throw new AssertionError("humidity 85: expected true, got " + actual);
        }
        System.out.println("PASS original");
    }
}
