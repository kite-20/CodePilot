public final class SavingTest {
    public static void main(String[] args) {
        Object result0 = Saving.points(400,550);
        if (!java.util.Objects.equals(result0, 2)) {
            throw new AssertionError("Saving example 0: expected " + 2 + ", got " + result0);
        }
        System.out.println("PASS original");
    }
}
