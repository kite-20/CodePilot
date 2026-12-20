public final class CrateRegression {
    public static void main(String[] args) {
        Object result0 = Crate.label("B,A,C");
        if (!java.util.Objects.equals(result0, "B|A|C")) {
            throw new AssertionError("Crate example 0: expected " + "B|A|C" + ", got " + result0);
        }
        Object result1 = Crate.label("a,A,B");
        if (!java.util.Objects.equals(result1, "a|A|B")) {
            throw new AssertionError("Crate example 1: expected " + "a|A|B" + ", got " + result1);
        }
        Object result2 = Crate.label("Z,Y,Z");
        if (!java.util.Objects.equals(result2, "Z|Y")) {
            throw new AssertionError("Crate example 2: expected " + "Z|Y" + ", got " + result2);
        }
        System.out.println("PASS regression");
    }
}
