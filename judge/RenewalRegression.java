import java.util.*;

public final class RenewalRegression {
    public static void main(String[] args) {
        Object actual0 = Renewal.allowed(-1);
        if (!Objects.equals(actual0, false)) {
            throw new AssertionError("Renewal case 0: expected " + false + ", got " + actual0);
        }
        Object actual1 = Renewal.allowed(0);
        if (!Objects.equals(actual1, true)) {
            throw new AssertionError("Renewal case 1: expected " + true + ", got " + actual1);
        }
        Object actual2 = Renewal.allowed(2);
        if (!Objects.equals(actual2, true)) {
            throw new AssertionError("Renewal case 2: expected " + true + ", got " + actual2);
        }
        Object actual3 = Renewal.allowed(3);
        if (!Objects.equals(actual3, true)) {
            throw new AssertionError("Renewal case 3: expected " + true + ", got " + actual3);
        }
        Object actual4 = Renewal.allowed(4);
        if (!Objects.equals(actual4, false)) {
            throw new AssertionError("Renewal case 4: expected " + false + ", got " + actual4);
        }
        Object actual5 = Renewal.allowed(10);
        if (!Objects.equals(actual5, false)) {
            throw new AssertionError("Renewal case 5: expected " + false + ", got " + actual5);
        }
        System.out.println("PASS regression");
    }
}
