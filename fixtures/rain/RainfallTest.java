import java.util.*;

public final class RainfallTest {
    public static void main(String[] args) {
        Object actual0 = Rainfall.daily(new int[]{4,-1,8});
        if (!Objects.equals(actual0, 6)) {
            throw new AssertionError("Rainfall case 0: expected " + 6 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
