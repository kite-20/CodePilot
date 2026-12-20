import java.util.*;

public final class LockerTest {
    public static void main(String[] args) {
        Object actual0 = Locker.cost(4);
        if (!Objects.equals(actual0, 6)) {
            throw new AssertionError("Locker case 0: expected " + 6 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
