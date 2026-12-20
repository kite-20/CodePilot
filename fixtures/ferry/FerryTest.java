public final class FerryTest {
    public static void main(String[] args) {
        Object result0 = Ferry.extras(19,4);
        if (!java.util.Objects.equals(result0, 2)) {
            throw new AssertionError("Ferry example 0: expected " + 2 + ", got " + result0);
        }
        System.out.println("PASS original");
    }
}
