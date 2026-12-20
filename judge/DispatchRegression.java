import java.util.*;

public final class DispatchRegression {
    public static void main(String[] args) {
        Object actual0 = Dispatch.release(false, false, true);
        if (!Objects.equals(actual0, true)) {
            throw new AssertionError("Dispatch case 0: expected " + true + ", got " + actual0);
        }
        Object actual1 = Dispatch.release(false, true, false);
        if (!Objects.equals(actual1, true)) {
            throw new AssertionError("Dispatch case 1: expected " + true + ", got " + actual1);
        }
        Object actual2 = Dispatch.release(true, true, true);
        if (!Objects.equals(actual2, false)) {
            throw new AssertionError("Dispatch case 2: expected " + false + ", got " + actual2);
        }
        Object actual3 = Dispatch.release(false, false, false);
        if (!Objects.equals(actual3, false)) {
            throw new AssertionError("Dispatch case 3: expected " + false + ", got " + actual3);
        }
        System.out.println("PASS regression");
    }
}
