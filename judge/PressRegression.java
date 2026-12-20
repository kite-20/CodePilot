import java.util.*;

public final class PressRegression {
    public static void main(String[] args) {
        Object actual0 = Press.discount(9);
        if (!Objects.equals(actual0, false)) {
            throw new AssertionError("Press case 0: expected " + false + ", got " + actual0);
        }
        Object actual1 = Press.discount(49);
        if (!Objects.equals(actual1, false)) {
            throw new AssertionError("Press case 1: expected " + false + ", got " + actual1);
        }
        Object actual2 = Press.discount(50);
        if (!Objects.equals(actual2, true)) {
            throw new AssertionError("Press case 2: expected " + true + ", got " + actual2);
        }
        Object actual3 = Press.discount(51);
        if (!Objects.equals(actual3, true)) {
            throw new AssertionError("Press case 3: expected " + true + ", got " + actual3);
        }
        Object actual4 = Press.discount(500);
        if (!Objects.equals(actual4, true)) {
            throw new AssertionError("Press case 4: expected " + true + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
