public final class DuesTest {
    public static void main(String[] args) {
        Object result0 = Dues.bill(100,10,true);
        if (!java.util.Objects.equals(result0, 60)) {
            throw new AssertionError("Dues example 0: expected " + 60 + ", got " + result0);
        }
        System.out.println("PASS original");
    }
}
