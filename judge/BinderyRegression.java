public final class BinderyRegression {
    public static void main(String[] args) {
        Object result0 = Bindery.style(79);
        if (!java.util.Objects.equals(result0, "LIGHT")) {
            throw new AssertionError("Bindery example 0: expected " + "LIGHT" + ", got " + result0);
        }
        Object result1 = Bindery.style(80);
        if (!java.util.Objects.equals(result1, "LIGHT")) {
            throw new AssertionError("Bindery example 1: expected " + "LIGHT" + ", got " + result1);
        }
        Object result2 = Bindery.style(1);
        if (!java.util.Objects.equals(result2, "LIGHT")) {
            throw new AssertionError("Bindery example 2: expected " + "LIGHT" + ", got " + result2);
        }
        Object result3 = Bindery.style(82);
        if (!java.util.Objects.equals(result3, "HEAVY")) {
            throw new AssertionError("Bindery example 3: expected " + "HEAVY" + ", got " + result3);
        }
        System.out.println("PASS regression");
    }
}
