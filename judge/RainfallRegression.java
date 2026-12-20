import java.util.*;

public final class RainfallRegression {
    public static void main(String[] args) {
        Object actual0 = Rainfall.daily(new int[]{});
        if (!Objects.equals(actual0, -1)) {
            throw new AssertionError("Rainfall case 0: expected " + -1 + ", got " + actual0);
        }
        Object actual1 = Rainfall.daily(new int[]{-1,-2});
        if (!Objects.equals(actual1, -1)) {
            throw new AssertionError("Rainfall case 1: expected " + -1 + ", got " + actual1);
        }
        Object actual2 = Rainfall.daily(new int[]{0,3,-1});
        if (!Objects.equals(actual2, 1)) {
            throw new AssertionError("Rainfall case 2: expected " + 1 + ", got " + actual2);
        }
        Object actual3 = Rainfall.daily(new int[]{2,4,6});
        if (!Objects.equals(actual3, 4)) {
            throw new AssertionError("Rainfall case 3: expected " + 4 + ", got " + actual3);
        }
        if (Rainfall.daily(new int[]{8,-1,4,-1}) != 6) {
            throw new AssertionError("rain independent asymmetric case");
        }
        System.out.println("PASS regression");
    }
}
