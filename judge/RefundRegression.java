public final class RefundRegression {
    public static void main(String[] args) {
        boolean value0 = Refund.eligible(true,false,false);
        if (value0 != true) throw new AssertionError("Refund example 0: expected true, got " + value0);
        boolean value1 = Refund.eligible(true,true,true);
        if (value1 != false) throw new AssertionError("Refund example 1: expected false, got " + value1);
        boolean value2 = Refund.eligible(false,false,true);
        if (value2 != false) throw new AssertionError("Refund example 2: expected false, got " + value2);
        boolean value3 = Refund.eligible(false,true,false);
        if (value3 != false) throw new AssertionError("Refund example 3: expected false, got " + value3);
        System.out.println("PASS regression");
    }
}
