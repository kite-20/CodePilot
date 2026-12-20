import java.util.*;

public final class LockerRegression {
    public static void main(String[] args) {
        Object actual0 = Locker.cost(0);
        if (!Objects.equals(actual0, 0)) {
            throw new AssertionError("Locker case 0: expected " + 0 + ", got " + actual0);
        }
        Object actual1 = Locker.cost(2);
        if (!Objects.equals(actual1, 0)) {
            throw new AssertionError("Locker case 1: expected " + 0 + ", got " + actual1);
        }
        Object actual2 = Locker.cost(3);
        if (!Objects.equals(actual2, 3)) {
            throw new AssertionError("Locker case 2: expected " + 3 + ", got " + actual2);
        }
        Object actual3 = Locker.cost(8);
        if (!Objects.equals(actual3, 15)) {
            throw new AssertionError("Locker case 3: expected " + 15 + ", got " + actual3);
        }
        Object actual4 = Locker.cost(24);
        if (!Objects.equals(actual4, 15)) {
            throw new AssertionError("Locker case 4: expected " + 15 + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
