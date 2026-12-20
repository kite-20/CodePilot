public final class FerryRegression {
    public static void main(String[] args) {
        Object result0 = Ferry.extras(0,0);
        if (!java.util.Objects.equals(result0, 0)) {
            throw new AssertionError("Ferry example 0: expected " + 0 + ", got " + result0);
        }
        Object result1 = Ferry.extras(2,6);
        if (!java.util.Objects.equals(result1, 0)) {
            throw new AssertionError("Ferry example 1: expected " + 0 + ", got " + result1);
        }
        Object result2 = Ferry.extras(15,1);
        if (!java.util.Objects.equals(result2, 1)) {
            throw new AssertionError("Ferry example 2: expected " + 1 + ", got " + result2);
        }
        Object result3 = Ferry.extras(15,0);
        if (!java.util.Objects.equals(result3, 2)) {
            throw new AssertionError("Ferry example 3: expected " + 2 + ", got " + result3);
        }
        Object result4 = Ferry.extras(Integer.MAX_VALUE,0);
        if (!java.util.Objects.equals(result4, 153391690)) {
            throw new AssertionError("Ferry example 4: expected " + 153391690 + ", got " + result4);
        }
        System.out.println("PASS regression");
    }
}
