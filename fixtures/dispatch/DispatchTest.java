import java.util.*;

public final class DispatchTest {
    public static void main(String[] args) {
        Object actual0 = Dispatch.release(true, false, true);
        if (!Objects.equals(actual0, false)) {
            throw new AssertionError("Dispatch case 0: expected " + false + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
