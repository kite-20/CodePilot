public final class UnloadTest {
    public static void main(String[] args) {
        Object result0 = Unload.ready(62,65,false);
        if (!java.util.Objects.equals(result0, true)) {
            throw new AssertionError("Unload example 0: expected " + true + ", got " + result0);
        }
        System.out.println("PASS original");
    }
}
