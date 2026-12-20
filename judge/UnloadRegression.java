public final class UnloadRegression {
    public static void main(String[] args) {
        Object result0 = Unload.ready(65,64,false);
        if (!java.util.Objects.equals(result0, true)) {
            throw new AssertionError("Unload example 0: expected " + true + ", got " + result0);
        }
        Object result1 = Unload.ready(20,60,false);
        if (!java.util.Objects.equals(result1, true)) {
            throw new AssertionError("Unload example 1: expected " + true + ", got " + result1);
        }
        Object result2 = Unload.ready(66,60,false);
        if (!java.util.Objects.equals(result2, false)) {
            throw new AssertionError("Unload example 2: expected " + false + ", got " + result2);
        }
        Object result3 = Unload.ready(50,50,true);
        if (!java.util.Objects.equals(result3, false)) {
            throw new AssertionError("Unload example 3: expected " + false + ", got " + result3);
        }
        System.out.println("PASS regression");
    }
}
