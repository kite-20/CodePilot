public final class BinderyTest {
    public static void main(String[] args) {
        Object result0 = Bindery.style(81);
        if (!java.util.Objects.equals(result0, "HEAVY")) {
            throw new AssertionError("Bindery example 0: expected " + "HEAVY" + ", got " + result0);
        }
        System.out.println("PASS original");
    }
}
