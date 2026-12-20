public final class SpecialRegression {
    public static void main(String[] args) {
        boolean value0 = Special.available(1);
        if (value0 != false) throw new AssertionError("Special example 0: expected false, got " + value0);
        boolean value1 = Special.available(2);
        if (value1 != true) throw new AssertionError("Special example 1: expected true, got " + value1);
        boolean value2 = Special.available(5);
        if (value2 != true) throw new AssertionError("Special example 2: expected true, got " + value2);
        boolean value3 = Special.available(6);
        if (value3 != false) throw new AssertionError("Special example 3: expected false, got " + value3);
        boolean value4 = Special.available(12);
        if (value4 != true) throw new AssertionError("Special example 4: expected true, got " + value4);
        boolean value5 = Special.available(30);
        if (value5 != false) throw new AssertionError("Special example 5: expected false, got " + value5);
        System.out.println("PASS regression");
    }
}
