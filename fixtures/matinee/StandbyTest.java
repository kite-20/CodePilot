public final class StandbyTest {
    public static void main(String[] args) {
        Object result0 = Standby.group(26);
        if (!java.util.Objects.equals(result0, 0)) {
            throw new AssertionError("Standby example 0: expected " + 0 + ", got " + result0);
        }
        System.out.println("PASS original");
    }
}
