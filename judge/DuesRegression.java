public final class DuesRegression {
    public static void main(String[] args) {
        Object result0 = Dues.bill(101,3,true);
        if (!java.util.Objects.equals(result0, 53)) {
            throw new AssertionError("Dues example 0: expected " + 53 + ", got " + result0);
        }
        Object result1 = Dues.bill(50,0,true);
        if (!java.util.Objects.equals(result1, 25)) {
            throw new AssertionError("Dues example 1: expected " + 25 + ", got " + result1);
        }
        Object result2 = Dues.bill(0,7,true);
        if (!java.util.Objects.equals(result2, 7)) {
            throw new AssertionError("Dues example 2: expected " + 7 + ", got " + result2);
        }
        Object result3 = Dues.bill(35,9,false);
        if (!java.util.Objects.equals(result3, 44)) {
            throw new AssertionError("Dues example 3: expected " + 44 + ", got " + result3);
        }
        System.out.println("PASS regression");
    }
}
