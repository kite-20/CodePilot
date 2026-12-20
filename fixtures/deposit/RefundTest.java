public final class RefundTest {
    public static void main(String[] args) {
        boolean value0 = Refund.eligible(true,true,false);
        if (value0 != false) throw new AssertionError("Refund example 0: expected false, got " + value0);
        System.out.println("PASS original");
    }
}
