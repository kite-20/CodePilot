public final class StudioRegression {
    public static void main(String[] args) {
        boolean value0 = Studio.open(9);
        if (value0 != true) throw new AssertionError("Studio example 0: expected true, got " + value0);
        boolean value1 = Studio.open(11);
        if (value1 != true) throw new AssertionError("Studio example 1: expected true, got " + value1);
        boolean value2 = Studio.open(12);
        if (value2 != false) throw new AssertionError("Studio example 2: expected false, got " + value2);
        boolean value3 = Studio.open(13);
        if (value3 != false) throw new AssertionError("Studio example 3: expected false, got " + value3);
        boolean value4 = Studio.open(14);
        if (value4 != true) throw new AssertionError("Studio example 4: expected true, got " + value4);
        boolean value5 = Studio.open(17);
        if (value5 != false) throw new AssertionError("Studio example 5: expected false, got " + value5);
        boolean value6 = Studio.open(23);
        if (value6 != false) throw new AssertionError("Studio example 6: expected false, got " + value6);
        System.out.println("PASS regression");
    }
}
