public final class StandbyRegression {
    public static void main(String[] args) {
        Object result0 = Standby.group(21);
        if (!java.util.Objects.equals(result0, 0)) {
            throw new AssertionError("Standby example 0: expected " + 0 + ", got " + result0);
        }
        Object result1 = Standby.group(27);
        if (!java.util.Objects.equals(result1, 1)) {
            throw new AssertionError("Standby example 1: expected " + 1 + ", got " + result1);
        }
        Object result2 = Standby.group(32);
        if (!java.util.Objects.equals(result2, 1)) {
            throw new AssertionError("Standby example 2: expected " + 1 + ", got " + result2);
        }
        Object result3 = Standby.group(33);
        if (!java.util.Objects.equals(result3, 2)) {
            throw new AssertionError("Standby example 3: expected " + 2 + ", got " + result3);
        }
        Object result4 = Standby.group(80);
        if (!java.util.Objects.equals(result4, 9)) {
            throw new AssertionError("Standby example 4: expected " + 9 + ", got " + result4);
        }
        System.out.println("PASS regression");
    }
}
