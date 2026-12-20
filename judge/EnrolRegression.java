public final class EnrolRegression {
    public static void main(String[] args) {
        boolean value0 = Enrol.allow(true,true,false);
        if (value0 != false) throw new AssertionError("Enrol example 0: expected false, got " + value0);
        boolean value1 = Enrol.allow(true,false,true);
        if (value1 != true) throw new AssertionError("Enrol example 1: expected true, got " + value1);
        boolean value2 = Enrol.allow(false,true,true);
        if (value2 != true) throw new AssertionError("Enrol example 2: expected true, got " + value2);
        boolean value3 = Enrol.allow(false,false,true);
        if (value3 != false) throw new AssertionError("Enrol example 3: expected false, got " + value3);
        System.out.println("PASS regression");
    }
}
