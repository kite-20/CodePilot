public final class SavingRegression {
    public static void main(String[] args) {
        Object result0 = Saving.points(20,20);
        if (!java.util.Objects.equals(result0, 0)) {
            throw new AssertionError("Saving example 0: expected " + 0 + ", got " + result0);
        }
        Object result1 = Saving.points(1,50);
        if (!java.util.Objects.equals(result1, 0)) {
            throw new AssertionError("Saving example 1: expected " + 0 + ", got " + result1);
        }
        Object result2 = Saving.points(1,51);
        if (!java.util.Objects.equals(result2, 1)) {
            throw new AssertionError("Saving example 2: expected " + 1 + ", got " + result2);
        }
        Object result3 = Saving.points(0,199);
        if (!java.util.Objects.equals(result3, 2)) {
            throw new AssertionError("Saving example 3: expected " + 2 + ", got " + result3);
        }
        Object result4 = Saving.points(0,1000000);
        if (!java.util.Objects.equals(result4, 10000)) {
            throw new AssertionError("Saving example 4: expected " + 10000 + ", got " + result4);
        }
        System.out.println("PASS regression");
    }
}
